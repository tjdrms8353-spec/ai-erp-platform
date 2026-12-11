"""검토·승인 서비스(4단계-5) — 사용자 검토/수정/승인/반려. 등록은 adapters가 수행.

원칙:
- 원본 ai_analyses·mapping_jobs 미수정 — 사용자 수정은 review_jobs에만
- 허용 필드(target_registry input_fields + 참조 선택)만 수정 가능
- 낙관적 잠금: version 불일치 시 수정·승인 차단
- validated≠승인, 승인≠등록 — 등록은 별도 API·상태
"""
import hashlib
import json
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError
from app.db.models.analysis import AiAnalysis
from app.db.models.files import UploadedFile
from app.db.models.mapping import MappingJob
from app.db.models.review import ReviewJob
from app.services.mapping.registry import get_target

REVIEW_SCHEMA_VERSION = "rs1"


def _err(detail: str, code: str, status: int = 422) -> AppError:
    return AppError(detail=detail, code=code, status_code=status)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _data_hash(data: dict) -> str:
    """승인 데이터 해시 — 승인 후 변경 감지용."""
    return hashlib.sha256(json.dumps(data, sort_keys=True, ensure_ascii=False, default=str).encode()).hexdigest()


def get_review(db: Session, workspace_id: int, review_id: int) -> ReviewJob:
    job = db.scalar(select(ReviewJob).where(
        ReviewJob.id == review_id, ReviewJob.workspace_id == workspace_id,
        ReviewJob.deleted_at.is_(None),
    ))
    if job is None:
        raise _err("검토 작업을 찾을 수 없습니다", "REVIEW_NOT_FOUND", 404)
    return job


def _extract_initial_data(mapping: MappingJob) -> dict:
    """매핑 후보 → 검토 초기 데이터. {필드: 값} 평면 구조(참조는 id 값)."""
    out = {}
    for field, spec in (mapping.mapped_data or {}).items():
        if isinstance(spec, dict) and "value" in spec:
            out[field] = spec["value"]
        else:
            out[field] = spec
    return out


def request_review(db: Session, workspace_id: int, user_id: int, mapping_id: int) -> tuple[ReviewJob, bool]:
    """매핑 결과 기반 검토 생성 — (review, reused). 매핑당 하나(UniqueConstraint)."""
    mapping = db.scalar(select(MappingJob).where(
        MappingJob.id == mapping_id, MappingJob.workspace_id == workspace_id,
    ))
    if mapping is None:
        raise _err("매핑 작업을 찾을 수 없습니다", "MAPPING_NOT_FOUND", 404)
    if not mapping.target_code:
        raise _err("등록 대상이 없는 문서는 검토할 수 없습니다 — 문서 유형을 확인하거나 재매핑해주세요", "TARGET_MISSING", 422)
    # 검증 오류가 있는 매핑도 검토 가능 — AI 추출 오류의 사용자 수정이 검토의 목적이다.
    # 초기 상태는 needs_edit이 되고 매핑 오류가 검증 결과로 이어진다.

    existing = db.scalar(select(ReviewJob).where(ReviewJob.mapping_job_id == mapping_id))
    if existing is not None and existing.deleted_at is None:
        return existing, True

    analysis = db.get(AiAnalysis, mapping.ai_analysis_id)
    file = db.get(UploadedFile, mapping.uploaded_file_id)
    if analysis is None or analysis.deleted_at is not None:
        raise _err("원본 분석이 삭제되어 검토할 수 없습니다", "ANALYSIS_UNAVAILABLE", 409)
    if file is None or file.deleted_at is not None:
        raise _err("원본 파일이 삭제되어 검토할 수 없습니다", "FILE_DELETED", 409)

    initial = _extract_initial_data(mapping)
    # 초기 상태 결정 — 매핑 오류 없음+검토 사유 없음이면 validated, 아니면 needs_edit
    has_errors = bool(mapping.errors) or mapping.status == "failed"
    needs_review = mapping.status in ("review", "failed")
    status = "validated" if (not has_errors and not needs_review) else "needs_edit"

    job = ReviewJob(
        workspace_id=workspace_id,
        uploaded_file_id=mapping.uploaded_file_id,
        ai_analysis_id=mapping.ai_analysis_id,
        mapping_job_id=mapping.id,
        requester_id=user_id,
        status=status,
        doc_type_code=mapping.doc_type_code,
        target_code=mapping.target_code,
        direction=mapping.direction,
        edited_data=initial,
        edit_history=[],
        version=1,
        validation={"errors": list(mapping.errors or []), "warnings": list(mapping.warnings or []),
                    "fatal": has_errors},
        warnings=list(mapping.warnings or [])[:50],
    )
    db.add(job)
    try:
        db.flush()
    except Exception:
        db.rollback()
        existing = db.scalar(select(ReviewJob).where(ReviewJob.mapping_job_id == mapping_id))
        if existing is not None:
            return existing, True
        raise
    write_audit(db, "review.create", workspace_id=workspace_id, user_id=user_id,
                entity_type="review_job", entity_id=job.id,
                summary={"mapping_id": mapping_id, "target": mapping.target_code, "status": status})
    db.commit()
    db.refresh(job)
    return job, False


# ── 수정 ─────────────────────────────────────────────
def _editable_fields(target_code: str) -> dict:
    """수정 가능 필드 — registry 입력 필드 + 참조/메타 선택 필드. 임의 필드 차단."""
    target = get_target(target_code) or {}
    fields = {k for k in (target.get("input_fields") or {})}
    # 참조 선택·메타 필드 — 대상별 허용 범위에 포함
    fields |= {"customer_id", "account_id", "category_id", "purchase_id", "memo",
               "doc_date", "expense_date", "txn_date", "order_date", "issue_date", "received_date",
               "title", "description", "payment_method", "payee", "doc_no", "direction"}
    return target.get("input_fields") or {k: {} for k in fields} | {k: {} for k in fields}


# 차단 패턴 — 테이블·SQL·코드 경로 지정 시도
_FORBIDDEN_KEYS = {"table", "sql", "query", "function", "callable", "module", "target_override",
                   "__class__", "exec", "eval"}


def edit_review(db: Session, workspace_id: int, user_id: int, review_id: int,
                edits: dict, version: int, reason: str | None = None) -> ReviewJob:
    """사용자 수정 — 허용 필드만, 버전 일치 필수. 수정 후 서버 재검증.

    승인 이후 수정하면 기존 승인은 무효화된다.
    """
    job = get_review(db, workspace_id, review_id)
    if job.status in ("registering", "registered"):
        raise _err("이미 등록 처리 중이거나 완료되어 수정할 수 없습니다", "REVIEW_LOCKED", 409)
    if job.status == "cancelled":
        raise _err("취소된 검토입니다", "REVIEW_CANCELLED", 409)
    if job.version != version:
        raise _err(f"다른 사용자가 먼저 수정했습니다(현재 버전 {job.version}) — 최신 데이터를 확인 후 다시 시도해주세요",
                   "REVIEW_VERSION_CONFLICT", 409)
    if not isinstance(edits, dict) or not edits:
        raise _err("수정할 데이터가 없습니다", "EDIT_EMPTY", 422)

    target = get_target(job.target_code) if job.target_code else None
    allowed = set((target or {}).get("input_fields") or {}) | {
        "customer_id", "account_id", "category_id", "purchase_id", "memo", "direction",
        "doc_date", "expense_date", "txn_date", "order_date", "issue_date", "received_date",
        "title", "description", "doc_category", "tags", "expires_at", "payment_method", "payee", "doc_no", "doc_type", "items",
    }

    history = list(job.edit_history or [])
    data = dict(job.edited_data or {})
    now = _utcnow().isoformat()
    for key, value in edits.items():
        if key in _FORBIDDEN_KEYS or key.startswith("_"):
            raise _err(f"필드({key})는 수정할 수 없습니다 — 임의 테이블·코드 지정은 차단됩니다",
                       "EDIT_FORBIDDEN_FIELD", 422)
        if key not in allowed:
            raise _err(f"필드({key})는 이 업무 대상에서 수정할 수 없습니다", "EDIT_NOT_ALLOWED", 422)
        before = data.get(key)
        if before != value:
            data[key] = value
            history.append({"field": key, "before": before, "after": value,
                            "user_id": user_id, "at": now, "reason": reason})
    if len(history) > 200:
        raise _err("수정 이력이 너무 많습니다", "EDIT_HISTORY_LIMIT", 422)

    was_approved = job.status == "approved"
    # 원자적 버전 증가 — 동시 수정 경합 차단
    res = db.execute(update(ReviewJob).where(
        ReviewJob.id == job.id, ReviewJob.version == version,
    ).values(version=version + 1))
    if res.rowcount == 0:
        db.rollback()
        raise _err("다른 사용자가 먼저 수정했습니다 — 최신 데이터를 확인 후 다시 시도해주세요",
                   "REVIEW_VERSION_CONFLICT", 409)

    job.edited_data = data
    job.edit_history = history[-200:]
    job.reviewer_id = user_id
    if was_approved:
        # 승인 후 수정 — 기존 승인 무효화(재승인 필요)
        job.status = "needs_edit"
        job.approver_id = None
        job.approved_at = None
        job.approved_version = None
        job.approved_hash = None
        write_audit(db, "review.approval_invalidated", workspace_id=workspace_id, user_id=user_id,
                    entity_type="review_job", entity_id=job.id,
                    summary={"reason": "승인 후 수정으로 무효화"})
    elif job.status not in ("rejected",):
        job.status = "needs_edit" if job.status == "validated" else job.status

    write_audit(db, "review.edit", workspace_id=workspace_id, user_id=user_id,
                entity_type="review_job", entity_id=job.id,
                summary={"fields": sorted(edits.keys()), "version": version + 1})
    db.commit()
    db.refresh(job)
    return job


# ── 재검증(승인 직전·수정 후 공통) ─────────────────────
def revalidate(db: Session, workspace_id: int, job: ReviewJob) -> dict:
    """최신 DB 기준 재검증 — 매핑 시점 이후 변경(비활성화·재고·잔량)을 반영.

    반환 {fatal, errors, warnings} — fatal이면 사용자 확인만으로 우회 불가.
    """
    from app.services.mapping.validators import validate_amounts, validate_date_value
    errors: list[str] = []
    warnings: list[str] = []
    fatal = False
    data = job.edited_data or {}
    target = get_target(job.target_code) if job.target_code else None

    if target is None or not target.get("supported"):
        return {"fatal": True, "errors": ["지원하지 않는 업무 대상입니다"], "warnings": []}

    # 필수 필드 검사 — 서버 채번·자동 연결·서버 재계산 필드는 사용자 필수 입력에서 제외.
    # doc_no: 매입·매출 서비스 자동 채번. file_id: 어댑터가 원본 파일 자동 연결.
    # supply/tax/total_amount: 품목 기반 대상은 업무 서비스가 서버 재계산 — AI·사용자 입력값을 신뢰하지 않음
    SERVER_ASSIGNED = {"doc_no", "file_id", "supply_amount", "tax_amount", "total_amount"}
    for field, spec in target["input_fields"].items():
        if field in SERVER_ASSIGNED:
            continue
        if spec.get("required") and data.get(field) in (None, "", []):
            errors.append(f"필수 입력({field})이 비어 있습니다")

    # 날짜
    for df in ("expense_date", "txn_date", "order_date", "issue_date", "received_date", "doc_date"):
        if data.get(df):
            ok, msg = validate_date_value(data[df], df)
            if not ok:
                errors.append(msg)

    # 금액 — 서버 검증 재사용(사용자 수정값도 검증 우회 불가)
    amount_fields = {f for f, s in target["input_fields"].items() if s.get("type") == "amount"}
    for af in amount_fields:
        val = data.get(af)
        if val is not None:
            try:
                from decimal import Decimal
                d = Decimal(str(val))
                if d <= 0 or d > Decimal("1000000000000"):
                    errors.append(f"{af}이 허용 범위를 벗어났습니다")
            except Exception:
                errors.append(f"{af}의 금액 형식이 올바르지 않습니다")
    items = data.get("items")
    if isinstance(items, list) and items:
        amounts = validate_amounts({"items": items,
                                    "supply_amount": data.get("supply_amount"),
                                    "tax_amount": data.get("tax_amount"),
                                    "total_amount": data.get("total_amount")})
        errors.extend(amounts["errors"])
        warnings.extend(amounts["warnings"])

    # 참조 무결성 — 최신 상태 기준
    from app.db.models.b2b.customer import Customer
    from app.db.models.b2b.product import Product
    from app.db.models.b2b.purchase import Purchase, PurchaseItem
    from app.db.models.b2c.account import PersonalAccount, PersonalCategory

    cid = data.get("customer_id")
    if cid and job.target_code and job.target_code.startswith("b2b"):
        c = db.scalar(select(Customer).where(Customer.id == cid, Customer.workspace_id == workspace_id))
        if c is None:
            fatal = True
            errors.append("선택한 거래처가 존재하지 않거나 다른 워크스페이스입니다")
        elif not c.is_active:
            fatal = True
            errors.append("거래처가 비활성화되어 등록할 수 없습니다 — 승인 시점 이후 변경되었습니다")
        else:
            role = "supplier" if job.target_code in ("b2b_expense", "b2b_purchase_draft") else "customer"
            if c.relation is not None:
                if role == "supplier" and c.relation not in ("supplier", "both"):
                    fatal = True
                    errors.append("매입 거래는 공급업체 또는 겸용 거래처만 가능합니다")
                if role == "customer" and c.relation not in ("customer", "both"):
                    fatal = True
                    errors.append("매출 거래는 고객사 또는 겸용 거래처만 가능합니다")

    if isinstance(items, list) and job.target_code in ("b2b_purchase_draft", "b2b_sale_quote_draft"):
        for it in items:
            pid = (it or {}).get("product_id")
            if pid:
                p = db.scalar(select(Product).where(Product.id == pid, Product.workspace_id == workspace_id))
                if p is None:
                    fatal = True
                    errors.append(f"상품(id={pid})이 존재하지 않습니다")
                elif not p.is_active:
                    fatal = True
                    errors.append(f"상품({p.name})이 비활성화되어 등록할 수 없습니다")

    if job.target_code == "b2c_transaction":
        aid = data.get("account_id")
        acc = db.scalar(select(PersonalAccount).where(
            PersonalAccount.id == aid, PersonalAccount.workspace_id == workspace_id)) if aid else None
        if acc is None:
            fatal = True
            errors.append("계좌가 존재하지 않거나 선택되지 않았습니다")
        elif not acc.is_active:
            fatal = True
            errors.append("계좌가 비활성화되어 등록할 수 없습니다")
        catid = data.get("category_id")
        if catid:
            cat = db.scalar(select(PersonalCategory).where(
                PersonalCategory.id == catid,
                (PersonalCategory.workspace_id == workspace_id) | (PersonalCategory.workspace_id.is_(None))))
            if cat is None or not cat.is_active:
                fatal = True
                errors.append("분류가 존재하지 않거나 비활성입니다")
            elif cat.type != (data.get("type") or "expense"):
                fatal = True
                errors.append("수입·지출 유형과 분류 유형이 일치하지 않습니다")

    if job.target_code == "b2b_expense":
        from app.db.models.b2b.expense import ExpenseCategory
        catid = data.get("category_id")
        cat = db.scalar(select(ExpenseCategory).where(
            ExpenseCategory.id == catid,
            (ExpenseCategory.workspace_id == workspace_id) | (ExpenseCategory.workspace_id.is_(None)))) if catid else None
        if catid and cat is None:
            fatal = True
            errors.append("경비 분류가 존재하지 않습니다")

    if job.target_code == "b2b_purchase_receipt_candidate":
        pid = data.get("purchase_id")
        p = db.scalar(select(Purchase).where(Purchase.id == pid, Purchase.workspace_id == workspace_id)) if pid else None
        if p is None:
            fatal = True
            errors.append("연결할 발주가 존재하지 않습니다")
        elif p.status in ("cancelled", "received"):
            fatal = True
            errors.append(f"발주가 {'취소' if p.status == 'cancelled' else '입고 완료'} 상태입니다")
        elif p.status == "draft":
            fatal = True
            errors.append("발주가 확정(ordered)되지 않아 입고할 수 없습니다")
        else:
            # 잔여 수량 재검증 — 승인 후 다른 입고가 처리됐을 수 있음
            for it in (items or []):
                pi_id = (it or {}).get("purchase_item_id")
                qty = (it or {}).get("qty") or (it or {}).get("quantity")
                if pi_id and qty is not None:
                    pi = db.get(PurchaseItem, pi_id)
                    if pi is None or pi.purchase_id != p.id:
                        fatal = True
                        errors.append("발주에 없는 품목입니다")
                    else:
                        remaining = float(pi.qty) - float(pi.received_qty or 0)
                        if float(qty) > remaining:
                            fatal = True
                            errors.append(f"품목 입고 수량({qty})이 잔여 수량({remaining})을 초과합니다 — 승인 후 변경되었습니다")

    # 원본 파일 참조 상태
    f = db.get(UploadedFile, job.uploaded_file_id)
    if f is None or f.deleted_at is not None:
        fatal = True
        errors.append("원본 파일이 삭제되어 등록할 수 없습니다")

    result = {"fatal": fatal or bool(errors), "errors": errors[:30], "warnings": warnings[:30],
              "validated_at": _utcnow().isoformat()}
    job.validation = result
    return result


def run_revalidation(db: Session, workspace_id: int, user_id: int, review_id: int) -> ReviewJob:
    """재검증 API용 — 결과를 저장하고 상태를 갱신(registered/registering 제외)."""
    job = get_review(db, workspace_id, review_id)
    if job.status in ("registering", "registered"):
        raise _err("이미 등록 처리 중이거나 완료되었습니다", "REVIEW_LOCKED", 409)
    result = revalidate(db, workspace_id, job)
    if job.status in ("pending", "needs_edit", "validated", "register_failed"):
        job.status = "needs_edit" if result["errors"] else "validated"
    write_audit(db, "review.revalidate", workspace_id=workspace_id, user_id=user_id,
                entity_type="review_job", entity_id=job.id,
                summary={"errors": len(result["errors"]), "status": job.status})
    db.commit()
    db.refresh(job)
    return job


# ── 승인·반려 ────────────────────────────────────────
def approve(db: Session, workspace_id: int, user_id: int, review_id: int, version: int) -> ReviewJob:
    """승인 — 검증 오류·필수값 누락 시 불가. 버전 불일치 차단. 승인≠등록."""
    job = get_review(db, workspace_id, review_id)
    if job.status == "registered":
        raise _err("이미 등록된 검토입니다", "ALREADY_REGISTERED", 409)
    if job.status == "registering":
        raise _err("등록 처리 중입니다", "REGISTRATION_IN_PROGRESS", 409)
    if job.status in ("rejected", "cancelled"):
        raise _err("반려·취소된 검토는 승인할 수 없습니다 — 검토 재개 후 승인해주세요", "REVIEW_CLOSED", 409)
    if job.version != version:
        raise _err(f"데이터가 변경되었습니다(현재 버전 {job.version}) — 최신 내용을 확인 후 승인해주세요",
                   "REVIEW_VERSION_CONFLICT", 409)
    if not job.target_code:
        raise _err("등록 대상이 없어 승인할 수 없습니다", "TARGET_MISSING", 422)

    # 승인 직전 최신 데이터 재검증 — 오류가 남아 있으면 승인 불가
    result = revalidate(db, workspace_id, job)
    if result["errors"]:
        job.status = "needs_edit"
        db.commit()
        raise _err("검증 오류가 남아 있어 승인할 수 없습니다: " + result["errors"][0],
                   "VALIDATION_ERRORS_REMAIN", 422)

    res = db.execute(update(ReviewJob).where(
        ReviewJob.id == job.id, ReviewJob.version == version,
        ReviewJob.status.in_(("pending", "validated", "needs_edit", "register_failed")),
    ).values(status="approved", version=version + 1))
    if res.rowcount == 0:
        db.rollback()
        raise _err("다른 사용자가 먼저 처리했거나 상태가 변경되었습니다 — 최신 상태를 확인해주세요",
                   "REVIEW_VERSION_CONFLICT", 409)

    job.status = "approved"
    job.approver_id = user_id
    job.approved_at = _utcnow().isoformat()
    job.approved_version = version + 1
    job.approved_hash = _data_hash(job.edited_data or {})
    write_audit(db, "review.approve", workspace_id=workspace_id, user_id=user_id,
                entity_type="review_job", entity_id=job.id,
                summary={"target": job.target_code, "version": version + 1,
                         "note": "승인은 등록이 아님 — 별도 등록 필요"})
    db.commit()
    db.refresh(job)
    return job


def reject(db: Session, workspace_id: int, user_id: int, review_id: int, reason: str) -> ReviewJob:
    job = get_review(db, workspace_id, review_id)
    if job.status in ("registered", "registering"):
        raise _err("등록 완료·처리 중인 검토는 반려할 수 없습니다 — 업무 취소 정책을 이용해주세요", "REVIEW_LOCKED", 409)
    if not reason or not reason.strip():
        raise _err("반려 사유를 입력해주세요", "REJECT_REASON_REQUIRED", 422)
    job.status = "rejected"
    job.reject_reason = reason.strip()[:500]
    job.approver_id = None
    job.approved_at = None
    job.approved_version = None
    job.approved_hash = None
    write_audit(db, "review.reject", workspace_id=workspace_id, user_id=user_id,
                entity_type="review_job", entity_id=job.id, summary={"reason": reason.strip()[:100]})
    db.commit()
    db.refresh(job)
    return job


def reopen(db: Session, workspace_id: int, user_id: int, review_id: int) -> ReviewJob:
    """반려·취소 → 검토 재개."""
    job = get_review(db, workspace_id, review_id)
    if job.status not in ("rejected", "cancelled"):
        raise _err("반려·취소 상태에서만 재개할 수 있습니다", "INVALID_STATE", 409)
    job.status = "needs_edit"
    write_audit(db, "review.reopen", workspace_id=workspace_id, user_id=user_id,
                entity_type="review_job", entity_id=job.id, summary={})
    db.commit()
    db.refresh(job)
    return job


def impact_preview(db: Session, workspace_id: int, job: ReviewJob) -> dict:
    """등록 영향 미리보기 — 실제 업무 상태를 변경하지 않는 읽기 전용 계산."""
    data = job.edited_data or {}
    impacts: list[str] = []
    target = job.target_code

    def _fmt_amount(v) -> str:
        try:
            return f"{int(v):,}원"
        except Exception:
            return str(v)

    if target == "b2b_expense":
        impacts.append(f"기업 경비 {_fmt_amount(data.get('amount') or data.get('total_amount'))} 증가 예정")
    elif target == "b2b_purchase_draft":
        impacts.append("매입 발주 초안(draft) 1건 생성 예정 — 발주 확정·입고·재고 변경 없음")
    elif target == "b2b_sale_quote_draft":
        impacts.append("매출 견적 초안(quote) 1건 생성 예정 — 출고·수금·재고 변경 없음")
    elif target == "b2b_purchase_receipt_candidate":
        from app.db.models.b2b.product import Product
        from app.db.models.b2b.purchase import PurchaseItem
        for it in (data.get("items") or []):
            pi = db.get(PurchaseItem, (it or {}).get("purchase_item_id") or 0)
            if pi and pi.product_id:
                prod = db.get(Product, pi.product_id)
                if prod and prod.track_inventory:
                    qty = (it or {}).get("qty") or (it or {}).get("quantity")
                    impacts.append(f"상품({prod.name}) 재고 {qty}개 증가 예정")
        if not impacts:
            impacts.append("입고 내역 등록 예정 — 재고 관리 상품만 재고 증가")
    elif target == "b2c_transaction":
        from app.db.models.b2c.account import PersonalAccount
        acc = db.get(PersonalAccount, data.get("account_id") or 0)
        amount = data.get("amount") or data.get("total_amount")
        if acc is not None and amount is not None:
            if acc.type == "card":
                impacts.append(f"카드({acc.name}) 부채 {_fmt_amount(amount)} 증가 예정 — 일반 자산과 분리")
            else:
                sign = "감소" if (data.get("type") or "expense") == "expense" else "증가"
                impacts.append(f"계좌({acc.name}) 잔액 {_fmt_amount(amount)} {sign} 예정")
        else:
            impacts.append("개인 거래 1건 등록 예정")
    elif target == "b2c_document":
        impacts.append("개인 문서함 문서 1건 생성 예정 — 원본 파일 연결")
    return {
        "target_code": target, "impacts": impacts,
        "note": "미리보기는 실제 업무 상태를 변경하지 않습니다 — 등록 시 서버 최종 계산 결과가 적용됩니다",
        "is_registration": False,
    }
