"""등록 어댑터(4단계-5) — 승인된 검토 데이터를 기존 업무 서비스로 실제 등록.

원자성 설계:
- 기존 업무 서비스는 내부에서 db.commit() 한다. 어댑터는 등록 실행 중 commit을 flush로
  대체(defer_commit)해, 상태 전이 + 업무 등록 + 결과 연결 + 감사를 하나의 커밋으로 묶는다.
- 실패 시 전체 롤백 — 업무 데이터 일부만 남지 않는다.
- 등록 성공 판정은 실제 커밋 완료 후에만 한다.

중복 방지:
- approved→registering 원자적 상태 전이(rowcount 검사)로 동일 승인의 동시·중복 등록 차단
- 멱등키 저장 — 재시도 시 기존 결과 반환
- 업무 서비스 자체 멱등(receive/create_transaction)과 중복 제약(doc_no)도 함께 작동

보안: 대상별 고정 어댑터 — 사용자·LLM이 실행 함수를 지정할 수 없다.
"""
from contextlib import contextmanager
from datetime import date, datetime, timezone
from decimal import Decimal

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError
from app.db.models.review import ReviewJob
from app.services.review.service import _err, _data_hash, get_review, revalidate


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


@contextmanager
def defer_commit(db: Session):
    """도메인 서비스의 내부 commit을 flush로 대체 — 어댑터 전체를 단일 커밋으로 묶는다.

    서비스가 내부적으로 rollback을 호출하면 전체가 롤백되므로,
    어댑터는 예외를 잡아 별도 트랜잭션으로 실패를 기록한다.
    """
    original_commit = db.commit
    original_rollback = db.rollback

    def _flush_only() -> None:
        db.flush()

    def _savepoint_rollback() -> None:
        # 서비스 오류 경로의 rollback — flush 기반 컨텍스트에서는 전체 롤백 대신
        # 예외 전파에 맡긴다(어댑터가 외부에서 진짜 rollback 수행).
        db.flush()

    try:
        object.__setattr__(db, "commit", _flush_only)
        object.__setattr__(db, "rollback", _savepoint_rollback)
        yield
    finally:
        try:
            object.__setattr__(db, "commit", original_commit)
            object.__setattr__(db, "rollback", original_rollback)
        except Exception:
            pass


def _to_date(v) -> date | None:
    if v is None or v == "":
        return None
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v)[:10])


def _to_dec(v) -> Decimal:
    return Decimal(str(v))


# ── 대상별 어댑터 — 허용 목록 고정, 임의 실행 불가 ─────────────
def _register_b2b_expense(db, ws, actor, job, data) -> tuple[str, int, dict]:
    from app.schemas.b2b import ExpenseCreate
    from app.services.b2b.expenses import create_expense
    req = ExpenseCreate(
        category_id=int(data["category_id"]),
        customer_id=int(data["customer_id"]) if data.get("customer_id") else None,
        expense_date=_to_date(data.get("expense_date") or data.get("doc_date")),
        amount=_to_dec(data.get("amount") or data.get("total_amount")),
        payee=(data.get("payee") or data.get("vendor") or "")[:200] or None,
        payment_method=(data.get("payment_method") or "")[:30] or None,
        memo=(data.get("memo") or "")[:2000] or None,
    )
    obj = create_expense(db, ws, actor, req)
    return "expense", obj.id, {"doc_no": obj.doc_no if hasattr(obj, "doc_no") else None,
                               "amount": str(obj.amount), "status": getattr(obj, "status", None)}


def _register_b2b_purchase_draft(db, ws, actor, job, data) -> tuple[str, int, dict]:
    from app.schemas.b2b import PurchaseCreate, PurchaseItemIn
    from app.services.b2b.purchases import create_purchase
    items = [PurchaseItemIn(
        product_id=it.get("product_id"),
        description=(it.get("description") or it.get("product_name") or "")[:500] or None,
        qty=_to_dec(it.get("qty") or it.get("quantity")),
        unit_price=_to_dec(it.get("unit_price")),
    ) for it in (data.get("items") or [])]
    if not items:
        raise _err("발주 품목이 없습니다", "ITEMS_REQUIRED", 422)
    req = PurchaseCreate(
        customer_id=int(data["customer_id"]),
        order_date=_to_date(data.get("order_date") or data.get("doc_date")),
        expected_date=_to_date(data.get("expected_date")),
        memo=(data.get("memo") or "")[:2000] or None,
        items=items,
    )
    obj = create_purchase(db, ws, actor, req)
    # 초안(draft) 생성만 — 자동 발주 확정·입고·재고 변경 없음
    return "purchase", obj.id, {"doc_no": obj.doc_no, "status": obj.status,
                                "total_amount": str(obj.total_amount)}


def _register_b2b_sale_quote(db, ws, actor, job, data) -> tuple[str, int, dict]:
    from app.schemas.b2b import SaleCreate, SaleItemIn
    from app.services.b2b.sales import create_sale
    items = [SaleItemIn(
        product_id=it.get("product_id"),
        description=(it.get("description") or it.get("product_name") or "")[:500] or None,
        qty=_to_dec(it.get("qty") or it.get("quantity")),
        unit_price=_to_dec(it.get("unit_price")),
    ) for it in (data.get("items") or [])]
    if not items:
        raise _err("견적 품목이 없습니다", "ITEMS_REQUIRED", 422)
    req = SaleCreate(
        customer_id=int(data["customer_id"]),
        issue_date=_to_date(data.get("issue_date") or data.get("doc_date")),
        due_date=_to_date(data.get("due_date")),
        memo=(data.get("memo") or "")[:2000] or None,
        items=items,
    )
    obj = create_sale(db, ws, actor, req)
    # 견적(quote) 생성만 — 자동 매출 확정·출고·수금·재고 변경 없음
    return "sale", obj.id, {"doc_no": obj.doc_no, "status": obj.status,
                            "total_amount": str(obj.total_amount)}


def _register_b2b_receipt(db, ws, actor, job, data) -> tuple[str, int, dict]:
    from app.schemas.b2b import ReceiptCreate, ReceiptItemIn
    from app.services.b2b.purchases import receive
    items = [ReceiptItemIn(
        purchase_item_id=int(it["purchase_item_id"]),
        qty=_to_dec(it.get("qty") or it.get("quantity")),
    ) for it in (data.get("items") or [])]
    if not items:
        raise _err("입고 품목이 없습니다 — 사용자가 실제 입고 수량을 명시해야 합니다", "ITEMS_REQUIRED", 422)
    req = ReceiptCreate(
        received_date=_to_date(data.get("received_date") or data.get("doc_date")) or date.today(),
        items=items,
        memo=(data.get("memo") or "")[:1000] or None,
    )
    # 업무 서비스 자체 멱등키 — 어댑터 재시도 시 중복 입고 방지 이중 방어
    obj = receive(db, ws, actor, int(data["purchase_id"]), req,
                  idem_key=f"review:{job.id}:receipt")
    return "purchase_receipt", obj.id, {"purchase_id": obj.purchase_id, "status": "received"}


def _register_b2c_transaction(db, ws, actor, job, data) -> tuple[str, int, dict]:
    from app.schemas.b2c import TransactionCreate
    from app.services.b2c.transactions import create_transaction
    req = TransactionCreate(
        account_id=int(data["account_id"]),
        category_id=int(data["category_id"]) if data.get("category_id") else None,
        txn_date=_to_date(data.get("txn_date") or data.get("doc_date")),
        type=data.get("type") or "expense",
        amount=_to_dec(data.get("amount") or data.get("total_amount")),
        payment_method=(data.get("payment_method") or "")[:30] or None,
        memo=(data.get("memo") or "")[:2000] or None,
    )
    obj = create_transaction(db, ws, actor, req, idem_key=f"review:{job.id}:txn")
    return "personal_transaction", obj.id, {"amount": str(obj.amount), "type": obj.type}


def _register_b2c_document(db, ws, actor, job, data) -> tuple[str, int, dict]:
    from app.db.models.b2c.document import PersonalDocument
    from sqlalchemy import select as _sel
    from app.schemas.b2c import PersonalDocCreate
    from app.services.b2c.documents import create_document
    # 동일 파일의 중복 문서 생성 방지 — file_id 연결 기준 선조회
    dup = db.scalar(_sel(PersonalDocument).where(
        PersonalDocument.workspace_id == ws, PersonalDocument.file_id == job.uploaded_file_id,
        PersonalDocument.deleted_at.is_(None)))
    if dup is not None:
        raise _err(f"이 파일로 이미 개인 문서(id={dup.id})가 등록되어 있습니다", "DUPLICATE_DOCUMENT", 409)
    req = PersonalDocCreate(
        title=(data.get("title") or "문서")[:200],
        doc_category=(data.get("doc_category") or data.get("doc_type") or "general")[:50],
        doc_date=_to_date(data.get("doc_date")),
        description=(data.get("description") or data.get("memo") or "")[:2000] or None,
        tags=[str(t)[:50] for t in (data.get("tags") or [])][:20] if isinstance(data.get("tags") or [], list) else [],
        file_id=job.uploaded_file_id,  # 원본 파일 연결 — 서버가 지정, 사용자 임의 지정 아님
    )
    obj = create_document(db, ws, actor, req)
    return "personal_document", obj.id, {"title": obj.title, "file_id": obj.file_id}


# 서버 고정 어댑터 레지스트리 — 임의 target 코드·함수 경로 실행 불가
ADAPTERS = {
    "b2b_expense": _register_b2b_expense,
    "b2b_purchase_draft": _register_b2b_purchase_draft,
    "b2b_sale_quote_draft": _register_b2b_sale_quote,
    "b2b_purchase_receipt_candidate": _register_b2b_receipt,
    "b2c_transaction": _register_b2c_transaction,
    "b2c_document": _register_b2c_document,
}


def _record_failure(db: Session, job_id: int, code: str, detail: str) -> None:
    """등록 실패 기록 — 별도 트랜잭션(원자적 등록 롤백 후)."""
    try:
        db.rollback()
    except Exception:
        pass
    job = db.get(ReviewJob, job_id)
    if job is None or job.status == "registered":
        return
    db.execute(update(ReviewJob).where(
        ReviewJob.id == job_id, ReviewJob.status == "registering",
    ).values(status="register_failed"))
    job.status = "register_failed"
    job.register_error_code = code
    job.register_error_detail = detail[:500]
    db.commit()


def register(db: Session, workspace_id: int, user_id: int, review_id: int,
             version: int, idem_key: str | None = None) -> ReviewJob:
    """승인된 검토를 실제 업무 데이터로 등록 — 단일 원자적 트랜잭션.

    순서: 대상 확인 → 권한은 API 계층 → 승인 상태·버전 확인 → 최신 데이터 재검증 →
    중복 검사 → 기존 업무 서비스 실행 → 결과 저장 → 감사. 전부 하나의 커밋.
    """
    job = get_review(db, workspace_id, review_id)

    # 멱등 재시도 — 이미 등록 완료면 기존 결과 반환(네트워크 유실 재시도 안전)
    if job.status == "registered":
        if idem_key and job.idempotency_key and job.idempotency_key != idem_key:
            raise _err("이미 다른 요청으로 등록 완료된 검토입니다", "IDEMPOTENCY_CONFLICT", 409)
        return job
    if job.status == "registering":
        # 이전 시도가 커밋 전 중단됐을 수 있음 — 정합성 복구는 재시도로 처리
        raise _err("등록 처리가 진행 중입니다 — 잠시 후 상태를 확인하거나 재시도해주세요",
                   "REGISTRATION_IN_PROGRESS", 409)

    adapter = ADAPTERS.get(job.target_code or "")
    if adapter is None:
        raise _err(f"업무 대상({job.target_code})은 등록을 지원하지 않습니다", "TARGET_UNSUPPORTED", 422)

    # 승인 상태·버전 검증 — 미승인·반려 등록 차단
    if job.status not in ("approved", "register_failed"):
        if job.status == "rejected":
            raise _err("반려된 검토는 등록할 수 없습니다", "REVIEW_REJECTED", 409)
        raise _err("승인되지 않은 검토는 등록할 수 없습니다 — 승인 후 등록해주세요", "NOT_APPROVED", 409)
    if job.status == "approved" and job.approver_id is None:
        raise _err("승인 정보가 없어 등록할 수 없습니다", "NOT_APPROVED", 409)
    if job.status == "approved":
        if job.approved_version != job.version:
            raise _err("승인 이후 데이터가 변경되었습니다 — 재승인 후 등록해주세요", "APPROVAL_STALE", 409)
        if job.approved_hash != _data_hash(job.edited_data or {}):
            raise _err("승인 데이터와 현재 데이터가 다릅니다 — 재승인 후 등록해주세요", "APPROVAL_STALE", 409)

    # 등록 직전 최신 데이터 재검증 — 승인 후 비활성화·상태 변경 반영
    result = revalidate(db, workspace_id, job)
    if result["errors"]:
        job.register_error_code = "VALIDATION_FAILED"
        job.register_error_detail = result["errors"][0][:500]
        db.commit()
        raise _err("등록 직전 검증 실패: " + result["errors"][0], "VALIDATION_FAILED", 422)

    if idem_key and len(idem_key) > 80:
        raise _err("Idempotency-Key는 80자 이하여야 합니다", "IDEMPOTENCY_KEY_INVALID", 422)
    if idem_key and job.idempotency_key and job.idempotency_key != idem_key \
            and job.status == "register_failed":
        raise _err("동일 검토에 다른 멱등키를 사용할 수 없습니다", "IDEMPOTENCY_CONFLICT", 409)

    # ── 원자적 등록: 상태 전이 + 업무 서비스 + 결과 연결 + 감사 = 단일 커밋 ──
    try:
        with defer_commit(db):
            # 1. 원자적 상태 전이 가드 — 동시 등록 경합 시 한쪽만 성공
            res = db.execute(update(ReviewJob).where(
                ReviewJob.id == job.id,
                ReviewJob.status.in_(("approved", "register_failed")),
            ).values(status="registering", register_attempts=ReviewJob.register_attempts + 1))
            if res.rowcount == 0:
                raise _err("다른 등록 요청이 먼저 처리 중입니다", "REGISTRATION_CONFLICT", 409)
            job.status = "registering"

            # 2. 기존 업무 서비스 실행 — 내부 commit은 defer_commit에서 flush로 대체됨
            record_type, record_id, payload = adapter(db, workspace_id, _Actor(user_id), job,
                                                      dict(job.edited_data or {}))

            # 3. 등록 결과 연결 — 같은 트랜잭션
            job.status = "registered"
            job.registered_record_type = record_type
            job.registered_record_id = record_id
            job.registered_at = _utcnow().isoformat()
            job.registered_payload = payload
            job.idempotency_key = idem_key or job.idempotency_key
            job.register_error_code = None
            job.register_error_detail = None

            write_audit(db, "review.register", workspace_id=workspace_id, user_id=user_id,
                        entity_type="review_job", entity_id=job.id,
                        summary={"target": job.target_code, "record_type": record_type,
                                 "record_id": record_id,
                                 "evidence": {"file_id": job.uploaded_file_id,
                                              "analysis_id": job.ai_analysis_id,
                                              "mapping_id": job.mapping_job_id,
                                              "approved_version": job.approved_version}})
        # 4. 실제 커밋 — 여기까지 도달해야만 등록 성공으로 확정
        db.commit()
    except AppError as e:
        _record_failure(db, review_id, e.code or "REGISTER_FAILED", e.detail or "")
        raise
    except Exception as e:  # noqa: BLE001 — 실패 기록 후 도메인 오류로 변환
        _record_failure(db, review_id, "REGISTER_FAILED", str(e)[:500])
        raise _err(f"등록 중 오류가 발생했습니다 — 업무 데이터는 롤백되었습니다: {str(e)[:200]}",
                   "REGISTER_FAILED", 500)

    db.refresh(job)
    return job


class _Actor:
    """기존 업무 서비스의 actor 인터페이스 — id 속성만 사용."""

    def __init__(self, user_id: int):
        self.id = user_id
