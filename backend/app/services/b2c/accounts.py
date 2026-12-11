"""개인 계좌 서비스 — CRUD + 잔액 집계.

정책:
- type: cash/bank/card. card는 결제수단 기록용 — 자산 합계에서 분리.
- 음수 잔액 허용(모든 유형) — 개인 가계부 기록 특성상 미기록 거래·마이너스 통장 존재.
- balance는 거래 서비스가 원자적으로 갱신 — 여기서 직접 수정하지 않음.
"""
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import NotFoundError
from app.db.models.b2c import AccountType, PersonalAccount
from app.db.models.core import User
from app.schemas.b2c import AccountCreate, AccountUpdate
from app.services.b2b.common import apply_updates


def _get(db: Session, workspace_id: int, account_id: int) -> PersonalAccount:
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


def list_accounts(db: Session, workspace_id: int, include_inactive: bool = False):
    stmt = select(PersonalAccount).where(
        PersonalAccount.workspace_id == workspace_id,
        PersonalAccount.deleted_at.is_(None),
    )
    if not include_inactive:
        stmt = stmt.where(PersonalAccount.is_active.is_(True))
    return list(db.scalars(stmt.order_by(PersonalAccount.id)).all())


def get_account(db: Session, workspace_id: int, account_id: int) -> PersonalAccount:
    return _get(db, workspace_id, account_id)


def create_account(db: Session, workspace_id: int, actor: User,
                   req: AccountCreate) -> PersonalAccount:
    account = PersonalAccount(
        workspace_id=workspace_id,
        name=req.name,
        type=req.type,
        initial_balance=req.initial_balance,
        balance=req.initial_balance,  # 초기 잔액 = 현재 잔액 시작점
        is_active=True,
    )
    db.add(account)
    db.flush()
    write_audit(
        db, "personal_account.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_account", entity_id=account.id,
        summary={"name": req.name, "type": req.type, "initial": str(req.initial_balance)},
    )
    db.commit()
    db.refresh(account)
    return account


def update_account(db: Session, workspace_id: int, actor: User,
                   account_id: int, req: AccountUpdate) -> PersonalAccount:
    """계좌 수정 — name/is_active만 변경 가능(잔액은 거래로만 변경)."""
    account = _get(db, workspace_id, account_id)
    changes = apply_updates(account, req.model_dump(exclude_unset=True))
    db.add(account)
    write_audit(
        db, "personal_account.update", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_account", entity_id=account.id,
        summary={k: str(v) for k, v in changes.items()},
    )
    db.commit()
    db.refresh(account)
    return account


def balance_summary(db: Session, workspace_id: int) -> dict:
    """유형별 잔액 집계 — cash+bank=자산, card는 부채 성격이라 별도 표시."""
    by_type = {"cash": Decimal("0"), "bank": Decimal("0"), "card": Decimal("0")}
    for acc in list_accounts(db, workspace_id):
        by_type[acc.type] = by_type.get(acc.type, Decimal("0")) + acc.balance
    return {
        "by_type": by_type,
        "asset_total": by_type["cash"] + by_type["bank"],
        "card_balance_total": by_type["card"],
    }
