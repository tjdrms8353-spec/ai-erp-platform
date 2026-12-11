"""개인 수입·지출 거래 서비스 — 잔액 원자 연동.

핵심 정합성 규칙:
- balance = initial_balance + 유효 수입 - 유효 지출 (등록·수정·삭제 시 동일 트랜잭션 갱신)
- 잔액 갱신은 UPDATE ... SET balance = balance + delta 원자 문장으로 처리(동시 거래 유실 방지)
- 수정 시: 기존 효과 상쇄(기존 계좌) → 신규 효과 적용(신규 계좌) — 계좌·유형·금액 변경 모두 커버
- 삭제(소프트) 시: 기존 효과 상쇄 — 취소 거래는 조회·집계에서 제외
- 날짜 정책: 과거·미래 모두 허용(가계부 정정·예정 기록) — txn_date는 사용자 입력 달력 날짜(KST) 그대로 저장
- 멱등키: Idempotency-Key 헤더 → 중복 등록 차단, 다른 내용 재사용 시 충돌
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError, NotFoundError
from app.db.models.b2c import PersonalAccount, PersonalTransaction, TransactionType
from app.db.models.core import User
from app.schemas.b2c import TransactionCreate, TransactionUpdate
from app.services.b2b.common import paginate
from app.services.b2c.categories import validate_category_for_txn
from app.services.core.idempotency import check_idempotency, record_idempotency


def _get(db: Session, workspace_id: int, txn_id: int) -> PersonalTransaction:
    txn = db.scalar(
        select(PersonalTransaction).where(
            PersonalTransaction.id == txn_id,
            PersonalTransaction.workspace_id == workspace_id,
            PersonalTransaction.deleted_at.is_(None),
        )
    )
    if not txn:
        raise NotFoundError("거래를 찾을 수 없습니다")
    return txn


def _get_account(db: Session, workspace_id: int, account_id: int) -> PersonalAccount:
    account = db.scalar(
        select(PersonalAccount).where(
            PersonalAccount.id == account_id,
            PersonalAccount.workspace_id == workspace_id,
            PersonalAccount.deleted_at.is_(None),
        )
    )
    if not account:
        raise NotFoundError("계좌를 찾을 수 없습니다")
    return account


def _effect(txn_type: str, amount: Decimal) -> Decimal:
    """거래가 잔액에 미치는 효과 — 수입 +, 지출 -."""
    return amount if txn_type == TransactionType.INCOME.value else -amount


def _apply_balance(db: Session, account_id: int, delta: Decimal) -> None:
    """원자적 잔액 갱신 — 동시 거래에서도 누락 없이 누적."""
    db.execute(
        update(PersonalAccount)
        .where(PersonalAccount.id == account_id)
        .values(balance=PersonalAccount.balance + delta)
    )


def list_transactions(db: Session, workspace_id: int, page: int, size: int,
                      from_date: date | None = None, to_date: date | None = None,
                      account_id: int | None = None, category_id: int | None = None,
                      type_: str | None = None):
    stmt = select(PersonalTransaction).where(
        PersonalTransaction.workspace_id == workspace_id,
        PersonalTransaction.deleted_at.is_(None),
    )
    if from_date:
        stmt = stmt.where(PersonalTransaction.txn_date >= from_date)
    if to_date:
        stmt = stmt.where(PersonalTransaction.txn_date <= to_date)
    if account_id:
        stmt = stmt.where(PersonalTransaction.account_id == account_id)
    if category_id:
        stmt = stmt.where(PersonalTransaction.category_id == category_id)
    if type_:
        stmt = stmt.where(PersonalTransaction.type == type_)
    stmt = stmt.order_by(PersonalTransaction.txn_date.desc(), PersonalTransaction.id.desc())
    return paginate(db, stmt, page, size)


def list_recent(db: Session, workspace_id: int, limit: int = 10):
    return list(db.scalars(
        select(PersonalTransaction)
        .where(
            PersonalTransaction.workspace_id == workspace_id,
            PersonalTransaction.deleted_at.is_(None),
        )
        .order_by(PersonalTransaction.txn_date.desc(), PersonalTransaction.id.desc())
        .limit(limit)
    ).all())


def get_transaction(db: Session, workspace_id: int, txn_id: int) -> PersonalTransaction:
    return _get(db, workspace_id, txn_id)


def create_transaction(db: Session, workspace_id: int, actor: User,
                       req: TransactionCreate, idem_key: str | None = None) -> PersonalTransaction:
    """거래 등록 — 잔액 갱신·멱등·감사를 단일 트랜잭션으로 처리."""
    payload = req.model_dump(mode="json")
    existing = check_idempotency(db, workspace_id, idem_key, payload, "personal_transaction")
    if existing:
        return db.get(PersonalTransaction, existing.ref_id)

    account = _get_account(db, workspace_id, req.account_id)
    if not account.is_active:
        raise AppError(detail="비활성화된 계좌에는 거래를 등록할 수 없습니다",
                       code="INACTIVE_ACCOUNT", status_code=422)
    if req.category_id is not None:
        validate_category_for_txn(db, workspace_id, req.category_id, req.type)

    txn = PersonalTransaction(
        workspace_id=workspace_id,
        account_id=req.account_id,
        category_id=req.category_id,
        txn_date=req.txn_date,
        type=req.type,
        amount=req.amount,
        payment_method=req.payment_method,
        memo=req.memo,
    )
    db.add(txn)
    db.flush()
    _apply_balance(db, account.id, _effect(req.type, req.amount))
    record_idempotency(db, workspace_id, idem_key, payload, "personal_transaction", txn.id)
    write_audit(
        db, "personal_transaction.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_transaction", entity_id=txn.id,
        summary={"account_id": req.account_id, "type": req.type, "amount": str(req.amount)},
    )
    db.commit()
    db.refresh(txn)
    return txn


def update_transaction(db: Session, workspace_id: int, actor: User,
                       txn_id: int, req: TransactionUpdate) -> PersonalTransaction:
    """거래 수정 — 기존 효과 상쇄 후 신규 효과 적용(계좌·유형·금액 변경 모두 커버)."""
    txn = _get(db, workspace_id, txn_id)
    data = req.model_dump(exclude_unset=True)

    new_account_id = data.get("account_id") or txn.account_id
    new_type = data.get("type") or txn.type
    new_amount = data.get("amount") if data.get("amount") is not None else txn.amount
    new_category_id = data.get("category_id") if "category_id" in data else txn.category_id

    new_account = _get_account(db, workspace_id, new_account_id)
    if not new_account.is_active:
        raise AppError(detail="비활성화된 계좌에는 거래를 등록할 수 없습니다",
                       code="INACTIVE_ACCOUNT", status_code=422)
    if new_category_id is not None:
        validate_category_for_txn(db, workspace_id, new_category_id, new_type)

    old_effect = _effect(txn.type, txn.amount)
    new_effect = _effect(new_type, new_amount)

    # 잔액 보정: 기존 계좌에서 기존 효과 상쇄 → 신규 계좌에 신규 효과 적용(원자 델타)
    # 계좌 동일 시에는 -old +new가 같은 문장 순서로 반영되어 실질 증감분만 적용됨
    if txn.account_id != new_account_id or old_effect != new_effect:
        _apply_balance(db, txn.account_id, -old_effect)
        _apply_balance(db, new_account_id, new_effect)

    for field in ("account_id", "category_id", "txn_date", "type", "amount",
                  "payment_method", "memo"):
        if field in data and data[field] is not None:
            setattr(txn, field, data[field])
    # category_id는 명시적 None 전달 시 해제 허용
    if "category_id" in data and data["category_id"] is None:
        txn.category_id = None
    txn.account_id = new_account_id

    db.add(txn)
    write_audit(
        db, "personal_transaction.update", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_transaction", entity_id=txn.id,
        summary={k: str(v) for k, v in data.items()},
    )
    db.commit()
    db.refresh(txn)
    return txn


def delete_transaction(db: Session, workspace_id: int, actor: User, txn_id: int) -> None:
    """거래 취소(소프트 삭제) — 잔액 효과 상쇄를 동일 트랜잭션으로 처리."""
    txn = _get(db, workspace_id, txn_id)
    _apply_balance(db, txn.account_id, -_effect(txn.type, txn.amount))
    txn.deleted_at = func.now()
    db.add(txn)
    write_audit(
        db, "personal_transaction.delete", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_transaction", entity_id=txn.id,
        summary={"account_id": txn.account_id, "type": txn.type, "amount": str(txn.amount)},
    )
    db.commit()


def account_transactions(db: Session, workspace_id: int, account_id: int,
                         page: int, size: int):
    _get_account(db, workspace_id, account_id)
    stmt = select(PersonalTransaction).where(
        PersonalTransaction.account_id == account_id,
        PersonalTransaction.workspace_id == workspace_id,
        PersonalTransaction.deleted_at.is_(None),
    ).order_by(PersonalTransaction.txn_date.desc(), PersonalTransaction.id.desc())
    return paginate(db, stmt, page, size)
