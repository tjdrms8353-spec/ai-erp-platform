"""문서 매핑 서비스 — AI 분석 결과 → 업무 입력 후보 변환·검증(4단계-4 핵심).

절대 원칙:
- 매핑은 후보 데이터만 생성한다. 거래처·상품·매출·매입·재고·수금·경비·계좌·가계부에 쓰지 않는다
- LLM을 다시 호출하지 않는다 — 저장된 분석 결과만 입력으로 사용(성능·비용)
- 원본 ai_analyses는 절대 수정하지 않는다
- validated 상태는 승인·등록이 아니다(4단계-5에서 승인 직전 재검증)
"""
from datetime import datetime, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError
from app.db.models.analysis import AiAnalysis
from app.db.models.b2b.expense import ExpenseCategory
from app.db.models.core import Workspace
from app.db.models.files import UploadedFile
from app.db.models.mapping import DOC_TYPE_CODES, DocumentType, MappingJob
from app.services.file_locks import file_reference_lock

from .dedup import check_duplicates, check_mapping_duplicate
from .direction import detect_direction
from .matchers import match_customer, match_product
from .personal_matchers import match_account, match_personal_category
from .registry import DOC_TYPE_TARGETS, TARGET_REGISTRY, get_target, targets_for
from .validators import validate_amounts, validate_common_fields

MAPPING_SCHEMA_VERSION = "ms1"


def _err(detail: str, code: str, status: int = 422) -> AppError:
    return AppError(detail=detail, code=code, status_code=status)


# ─────────────────────────────────────────────────────────────
# 문서 유형 시드 — 시스템 기본 9종(workspace_id NULL). 중복 시드 방지.
# ─────────────────────────────────────────────────────────────
DOC_TYPE_NAMES = {
    "receipt": "영수증", "purchase_order": "발주서", "statement": "거래명세서",
    "quote": "견적서", "tax_invoice": "세금계산서", "receiving_report": "입고 확인서",
    "contract": "계약서", "general": "일반 문서", "unknown": "미분류 문서",
}
CORE_REQUIRED = {
    "receipt": ["total_amount", "doc_date"],
    "purchase_order": ["vendor_name", "doc_number", "total_amount"],
    "statement": ["vendor_name", "total_amount"],
    "quote": ["vendor_name", "total_amount"],
    "tax_invoice": ["vendor_name", "business_number", "total_amount"],
    "receiving_report": ["doc_number", "doc_date"],
    "contract": [],
    "general": [],
    "unknown": [],
}


def seed_document_types(db: Session) -> int:
    """시스템 기본 문서 유형 9종 시드 — 이미 있으면 건너뜀(중복 방지). 생성 수 반환."""
    created = 0
    for code in DOC_TYPE_CODES:
        exists = db.scalar(select(DocumentType).where(
            DocumentType.workspace_id.is_(None), DocumentType.code == code,
        ))
        if exists is not None:
            continue
        business_targets = DOC_TYPE_TARGETS.get(code, {}).get("business", [])
        personal_targets = DOC_TYPE_TARGETS.get(code, {}).get("personal", [])
        ws_types = []
        if business_targets or code in ("receipt",):
            ws_types.append("SOLE_PROPRIETOR")
            ws_types.append("COMPANY")
        if personal_targets:
            ws_types.append("PERSONAL")
        db.add(DocumentType(
            workspace_id=None, code=code, name=DOC_TYPE_NAMES[code],
            workspace_types=sorted(set(ws_types)),
            target_candidates=sorted(set(business_targets + personal_targets)),
            required_fields=CORE_REQUIRED.get(code, []),
            optional_fields=["supply_amount", "tax_amount", "items", "business_number",
                             "customer_name", "currency", "payment_method"],
            field_mapping={},  # 실제 매핑은 target_registry 코드에 고정 — 임의 매핑 차단
            validation_rules={"amount_check": True, "date_check": True, "tax_policy": "vat10_if_present"},
            is_system=True, is_active=True, version=1,
        ))
        created += 1
    if created:
        db.commit()
    return created


def get_document_type(db: Session, workspace_id: int, code: str) -> DocumentType | None:
    """워크스페이스 커스텀 우선, 없으면 시스템 기본 유형."""
    custom = db.scalar(select(DocumentType).where(
        DocumentType.workspace_id == workspace_id, DocumentType.code == code,
        DocumentType.is_active.is_(True),
    ).order_by(DocumentType.version.desc()))
    if custom is not None:
        return custom
    return db.scalar(select(DocumentType).where(
        DocumentType.workspace_id.is_(None), DocumentType.code == code,
        DocumentType.is_active.is_(True),
    ).order_by(DocumentType.version.desc()))


# ─────────────────────────────────────────────────────────────
# 매핑 실행
# ─────────────────────────────────────────────────────────────
def _select_target(ws_type: str, doc_type: str, direction: str | None) -> tuple[str | None, list]:
    """방향 판단 결과와 워크스페이스 유형으로 대상 선택. 불명확하면 None."""
    scope = "personal" if ws_type == "PERSONAL" else "business"
    codes = (DOC_TYPE_TARGETS.get(doc_type) or {}).get(scope) or []
    if not codes:
        return None, []
    if len(codes) == 1:
        return codes[0], codes
    # 복수 후보(매입/매출) — 방향으로 결정, 불명확하면 None
    if direction == "purchase":
        pick = next((c for c in codes if "purchase" in c), None)
        return pick, codes
    if direction == "sale":
        pick = next((c for c in codes if "sale" in c), None)
        return pick, codes
    return None, codes


def request_mapping(db: Session, workspace_id: int, user_id: int, analysis_id: int,
                    force: bool = False) -> tuple[MappingJob, bool]:
    """매핑 요청 — (mapping_job, reused). 동기 처리(LLM 호출 없음).

    - 분석이 completed/review 상태여야 함(failed·진행 중 불가)
    - 동일 분석·대상·버전의 매핑이 있으면 재사용(force면 재매핑 이력 생성)
    - 삭제된 파일·분석은 차단
    """
    analysis = db.scalar(select(AiAnalysis).where(
        AiAnalysis.id == analysis_id,
        AiAnalysis.workspace_id == workspace_id,
        AiAnalysis.deleted_at.is_(None),
    ))
    if analysis is None:
        raise _err("AI 분석 작업을 찾을 수 없습니다", "ANALYSIS_NOT_FOUND", 404)
    if analysis.status in ("pending", "processing"):
        raise _err("분석이 아직 완료되지 않았습니다", "ANALYSIS_NOT_COMPLETED", 409)
    if analysis.status not in ("completed", "review"):
        raise _err("실패한 분석 결과는 매핑할 수 없습니다", "ANALYSIS_UNAVAILABLE", 422)

    file = db.scalar(select(UploadedFile).where(
        UploadedFile.id == analysis.uploaded_file_id,
        UploadedFile.workspace_id == workspace_id,
        UploadedFile.deleted_at.is_(None),
    ))
    if file is None:
        raise _err("원본 파일이 삭제되어 매핑할 수 없습니다", "FILE_DELETED", 409)

    ws = db.get(Workspace, workspace_id)
    if ws is None:
        raise _err("워크스페이스를 찾을 수 없습니다", "WORKSPACE_NOT_FOUND", 404)

    doc_type = analysis.doc_type or "unknown"
    extracted = analysis.extracted or {}

    # 문서 유형 설정 조회 — 미지원 유형은 보관 후보로
    dtype = get_document_type(db, workspace_id, doc_type)
    doc_version = dtype.version if dtype else 1

    # 거래 방향 판단(발주서·명세서 등)
    direction_info = detect_direction(db, workspace_id, extracted, doc_type)
    direction = direction_info["direction"]

    target_code, target_options = _select_target(ws.type, doc_type, direction)

    # 동일 매핑 재사용 검사
    dup = check_mapping_duplicate(db, workspace_id, analysis_id, target_code, doc_version)
    if dup.get("duplicate") and not force:
        existing = db.get(MappingJob, dup["existing_id"])
        if existing is not None:
            return existing, True

    # ── 매핑 실행(후보 생성) ──
    warnings: list[str] = []
    errors: list[str] = []
    validation: dict = {}
    candidates: dict = {}
    mapped_data: dict = {}
    review_reasons: list[str] = []

    warnings.extend(direction_info["evidence"])
    review_reasons.extend(direction_info["reasons"])

    target = get_target(target_code) if target_code else None
    if target_code is None:
        if not target_options:
            errors.append(f"문서 유형({doc_type})은 이 워크스페이스 유형에서 지원하는 업무 대상이 없습니다 — 문서 보관 후보로만 처리할 수 있습니다")
        else:
            errors.append("거래 방향을 확정할 수 없어 업무 대상을 선택하지 못했습니다 — 사용자 확인이 필요합니다")
        status = "review" if target_options else "failed"
    elif target is None or not target.get("supported"):
        errors.append("지원하지 않는 업무 대상입니다")
        status = "failed"
    else:
        status = _execute_mapping(
            db, workspace_id, ws.type, target_code, target, extracted,
            analysis, dtype, mapped_data, candidates, validation, warnings, errors, review_reasons,
        )

    # 중복 검사 — 매칭된 거래처가 있으면 그 기준으로
    customer_id = None
    cm = candidates.get("customer") or {}
    if cm.get("matched") and cm.get("status") == "matched":
        customer_id = cm["matched"].get("id")
    duplicates = check_duplicates(db, workspace_id, target_code, extracted, customer_id)
    if duplicates["review_required"]:
        review_reasons.append(duplicates["summary"])

    # 최종 상태 결정 — validated는 '오류 없음+검토 사유 없음'일 때만. 승인이 아님
    if errors:
        if status != "failed":
            status = "failed"
    elif review_reasons or duplicates["review_required"]:
        status = "review"
    elif status not in ("failed", "review"):
        status = "validated"

    key = dup.get("key") or f"analysis:{analysis_id}|target:{target_code}|ver:{doc_version}"
    job = MappingJob(
        workspace_id=workspace_id,
        uploaded_file_id=file.id,
        ai_analysis_id=analysis.id,
        requester_id=user_id,
        status=status,
        doc_type_code=doc_type,
        target_code=target_code,
        direction=direction,
        doc_type_version=doc_version,
        mapped_data=mapped_data,
        candidates=candidates,
        validation=validation,
        duplicates=duplicates,
        warnings=warnings[:50],
        errors=errors[:50],
        mapping_key=key,
    )
    db.add(job)
    db.flush()
    write_audit(db, "mapping.request", workspace_id=workspace_id, user_id=user_id,
                entity_type="mapping_job", entity_id=job.id,
                summary={"analysis_id": analysis.id, "target": target_code, "status": status,
                         "note": "후보 데이터만 생성 — 업무 데이터 미등록"})
    db.commit()
    db.refresh(job)
    return job, False


def _execute_mapping(db: Session, workspace_id: int, ws_type: str, target_code: str, target: dict,
                     extracted: dict, analysis: AiAnalysis, dtype: DocumentType | None,
                     mapped_data: dict, candidates: dict, validation: dict,
                     warnings: list, errors: list, review_reasons: list) -> str:
    """대상별 후보 데이터 생성. 반환: 초기 상태(이후 오케스트레이터가 최종 결정)."""
    required = list(dtype.required_fields) if dtype else []
    common = validate_common_fields(extracted, required)
    errors.extend(common["errors"])
    warnings.extend(common["warnings"])

    # 금액 서버 검증 — 금액 필드를 쓰는 대상만
    uses_amounts = any(f.get("type") == "amount" for f in target["input_fields"].values())
    if uses_amounts and (extracted.get("total_amount") is not None or extracted.get("items")):
        amounts = validate_amounts(extracted)
        validation["amounts"] = amounts
        errors.extend(amounts["errors"])
        warnings.extend(amounts["warnings"])
        if not amounts["valid"]:
            review_reasons.append("금액 검증에 실패한 항목이 있습니다 — 승인 가능한 상태가 아닙니다")
        elif amounts["warnings"]:
            review_reasons.append("금액 불일치가 있습니다 — 원문과 서버 계산을 확인해주세요")

    # ── 필드 매핑: registry의 input_fields만 해석(임의 필드·테이블 지정 불가) ──
    for out_field, spec in target["input_fields"].items():
        src = spec["source"]
        if src.startswith("_"):
            continue  # 매칭 기반 필드는 아래에서 처리
        value = extracted.get(src)
        if value is not None:
            mapped_data[out_field] = {
                "value": value, "source_field": src,
                "original": value,  # 원문 값과 정규화 값 분리 원칙 — 현재는 변환 없음
            }
        elif spec.get("required"):
            errors.append(f"필수 입력({out_field})의 원천 필드({src})가 비어 있습니다")

    # ── 대상별 참조 매칭 ──
    if target_code in ("b2b_expense", "b2b_purchase_draft", "b2b_sale_quote_draft"):
        role = "supplier" if target_code in ("b2b_expense", "b2b_purchase_draft") else "customer"
        cm = match_customer(db, workspace_id, extracted.get("vendor_name"),
                            extracted.get("business_number"), required_role=role)
        candidates["customer"] = cm
        if cm["status"] == "matched" and cm["matched"] and not cm["matched"].get("role_blocked_reason"):
            mapped_data["customer_id"] = {"value": cm["matched"]["id"], "source_field": "_customer_match",
                                          "original": extracted.get("vendor_name"), "method": cm["method"]}
        elif cm["status"] in ("review", "blocked"):
            review_reasons.extend(cm["reasons"])
        elif cm["status"] == "not_found":
            review_reasons.extend(cm["reasons"])

    if target_code == "b2b_expense":
        # 경비 분류 후보 — 시스템+사용자 정의(활성만). 자동 생성 없음
        cats = list(db.scalars(select(ExpenseCategory).where(
            (ExpenseCategory.workspace_id == workspace_id) | (ExpenseCategory.workspace_id.is_(None)),
        )).all())
        candidates["expense_category"] = {
            "status": "select_required", "review_required": True,
            "candidates": [{"id": c.id, "name": c.name, "is_system": c.is_system} for c in cats],
            "reasons": ["경비 분류는 사용자 확인이 필요합니다 — 추출 데이터만으로 확정하지 않습니다"],
        }
        review_reasons.append("경비 분류를 선택해야 합니다")
        # 메모 자동 생성 — 문서 근거 참조
        if "memo" in target["input_fields"]:
            mapped_data["memo"] = {"value": f"영수증 문서(분석 #{analysis.id})에서 매핑",
                                   "source_field": "_generated", "original": None}

    if target_code in ("b2b_purchase_draft", "b2b_sale_quote_draft", "b2b_purchase_receipt_candidate"):
        items = extracted.get("items") or []
        item_results = []
        any_review = False
        for item in items:
            pm = match_product(db, workspace_id, item)
            row = {
                "extracted": {"name": item.get("name"), "quantity": item.get("quantity"),
                              "unit_price": item.get("unit_price"), "amount": item.get("amount")},
                "match": pm,
            }
            if pm["status"] == "matched":
                row["product_id"] = pm["matched"]["id"]
                row["track_inventory"] = pm["matched"]["track_inventory"]
            else:
                any_review = True
                review_reasons.extend(pm["reasons"][:1])
            item_results.append(row)
        candidates["products"] = item_results
        if not items and target["input_fields"].get("items", {}).get("required"):
            errors.append("품목이 추출되지 않았습니다 — 발주/명세서는 품목이 필요합니다")
        if any_review:
            review_reasons.append("일부 품목의 상품 확인이 필요합니다")

    if target_code == "b2b_purchase_receipt_candidate":
        _match_purchase_receipt(db, workspace_id, extracted, candidates, mapped_data,
                                errors, review_reasons)

    if target_code == "b2c_transaction":
        am = match_account(db, workspace_id, extracted.get("payment_method"))
        candidates["account"] = am
        review_reasons.extend(am["reasons"][:1])
        if am.get("matched"):
            mapped_data["account_id"] = {"value": am["matched"]["id"], "source_field": "_account_match",
                                         "original": extracted.get("payment_method"), "method": "payment_hint"}
        cm = match_personal_category(db, workspace_id, extracted.get("vendor_name"),
                                     extracted.get("items") or [], txn_type="expense")
        candidates["personal_category"] = cm
        review_reasons.extend(cm["reasons"][:1])
        if cm.get("matched"):
            mapped_data["category_id"] = {"value": cm["matched"]["id"], "source_field": "_category_match",
                                          "original": extracted.get("vendor_name"), "method": "keyword_suggest"}
        mapped_data["type"] = {"value": "expense", "source_field": "_fixed", "original": None}

    return "completed"


def _match_purchase_receipt(db: Session, workspace_id: int, extracted: dict,
                            candidates: dict, mapped_data: dict,
                            errors: list, review_reasons: list) -> None:
    """입고 확인서 → 기존 발주 연결. 초과 입고는 오류. 실제 입고·재고 변경 없음."""
    from app.db.models.b2b.purchase import Purchase, PurchaseItem
    doc_no = (extracted.get("doc_number") or "").strip()
    result = {"status": "not_found", "matched": None, "candidates": [], "items_check": [], "reasons": []}
    candidates["purchase"] = result
    if not doc_no:
        errors.append("입고 확인서에서 발주번호를 찾을 수 없습니다")
        result["reasons"].append("발주번호가 불명확합니다 — 사용자 확인이 필요합니다")
        review_reasons.append("연결할 발주를 확인해주세요")
        return

    hits = list(db.scalars(select(Purchase).where(
        Purchase.workspace_id == workspace_id,
        Purchase.doc_no == doc_no,
    )).all())
    if not hits:
        # 발주번호가 문서번호와 다를 수 있음 — 공급처 기반 후보는 제공하지 않음(오매핑 위험)
        errors.append(f"발주번호({doc_no})에 해당하는 발주가 없습니다")
        result["reasons"].append("일치하는 발주가 없습니다 — 발주번호를 확인해주세요")
        review_reasons.append("연결할 발주를 확인해주세요")
        return
    if len(hits) > 1:
        result["status"] = "review"
        result["candidates"] = [{"id": p.id, "doc_no": p.doc_no, "status": p.status} for p in hits]
        result["reasons"].append("동일 발주번호가 여러 개입니다 — 사용자 확인이 필요합니다")
        review_reasons.extend(result["reasons"])
        return

    purchase = hits[0]
    result["matched"] = {"id": purchase.id, "doc_no": purchase.doc_no, "status": purchase.status}
    if purchase.status in ("cancelled", "received"):
        errors.append(f"발주({doc_no})가 {'취소' if purchase.status == 'cancelled' else '입고 완료'} 상태입니다 — 신규 입고 후보를 만들 수 없습니다")
        result["status"] = "blocked"
        return
    if purchase.status == "draft":
        review_reasons.append("발주가 아직 확정(ordered)되지 않았습니다 — 입고 후보로 적합한지 확인이 필요합니다")

    # 품목별 잔여 수량 검증 — 초과 입고는 오류
    items = extracted.get("items") or []
    p_items = list(db.scalars(select(PurchaseItem).where(PurchaseItem.purchase_id == purchase.id)).all())
    over = False
    for extracted_item in items:
        name = (extracted_item.get("name") or "").strip()
        qty = extracted_item.get("quantity")
        matched_pi = None
        for pi in p_items:
            desc = (pi.description or "").strip()
            prod_name = ""
            if pi.product_id:
                from app.db.models.b2b.product import Product
                prod = db.get(Product, pi.product_id)
                prod_name = (prod.name if prod else "").strip()
            if name and (name == desc or name == prod_name):
                matched_pi = pi
                break
        row = {"extracted_name": name, "extracted_qty": qty}
        if matched_pi is None:
            row["issue"] = "발주 품목에 없는 상품입니다 — 자동으로 추가하지 않습니다"
            review_reasons.append(f"품목({name})이 발주에 없습니다")
        else:
            remaining = float(matched_pi.qty) - float(matched_pi.received_qty or 0)
            row["purchase_item_id"] = matched_pi.id
            row["ordered_qty"] = float(matched_pi.qty)
            row["received_qty"] = float(matched_pi.received_qty or 0)
            row["remaining_qty"] = remaining
            if qty is not None and float(qty) > remaining:
                row["issue"] = f"입고 수량({qty})이 잔여 수량({remaining})을 초과합니다"
                errors.append(f"품목({name})의 입고 수량이 잔여 입고 가능 수량을 초과합니다")
                over = True
        result["items_check"].append(row)
    result["status"] = "error" if over else "matched"
    if result["status"] == "matched":
        mapped_data["purchase_id"] = {"value": purchase.id, "source_field": "_purchase_match",
                                      "original": doc_no, "method": "docno_exact"}


# ─────────────────────────────────────────────────────────────
# 조회·재매핑
# ─────────────────────────────────────────────────────────────
def list_jobs(db: Session, workspace_id: int, page: int, size: int,
              status: str | None = None) -> tuple[list, int]:
    conds = [MappingJob.workspace_id == workspace_id]
    if status:
        conds.append(MappingJob.status == status)
    total = db.scalar(select(func.count(MappingJob.id)).where(*conds)) or 0
    items = list(db.scalars(select(MappingJob).where(*conds)
                            .order_by(MappingJob.created_at.desc())
                            .offset((page - 1) * size).limit(size)).all())
    return items, total


def get_job(db: Session, workspace_id: int, job_id: int) -> MappingJob:
    job = db.scalar(select(MappingJob).where(
        MappingJob.id == job_id, MappingJob.workspace_id == workspace_id,
    ))
    if job is None:
        raise _err("매핑 작업을 찾을 수 없습니다", "MAPPING_NOT_FOUND", 404)
    return job


def supported_targets(db: Session, workspace_id: int, ws_type: str) -> list[dict]:
    """지원 가능한 업무 대상 목록 — 미구현 업무는 포함하지 않는다."""
    out = []
    for code, target in TARGET_REGISTRY.items():
        if ws_type in target["workspace_types"]:
            out.append({
                "code": code, "label": target["label"], "doc_types": target["doc_types"],
                "module": target["module"], "supported": target["supported"],
                "unsupported_reason": target["unsupported_reason"],
                "input_fields": {k: {"type": v["type"], "required": v["required"]}
                                 for k, v in target["input_fields"].items()},
            })
    return out
