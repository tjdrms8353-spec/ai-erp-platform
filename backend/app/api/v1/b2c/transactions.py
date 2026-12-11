"""개인 수입·지출 API — /transactions (PERSONAL 전용)."""
from datetime import date

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import Page
from app.schemas.b2c import TransactionCreate, TransactionResponse, TransactionUpdate
from app.services.b2c import transactions as svc

router = APIRouter(prefix="/transactions", tags=["personal-transactions"])

CanRead = require_module("transactions")
CanWrite = require_module("transactions", MemberRole.MEMBER)


def _to_response(txn) -> TransactionResponse:
    resp = TransactionResponse.model_validate(txn)
    resp.account_name = txn.account.name if getattr(txn, "account", None) else None
    resp.category_name = txn.category.name if getattr(txn, "category", None) else None
    return resp


@router.get("/recent", response_model=list[TransactionResponse])
def recent_transactions(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    limit: int = Query(10, ge=1, le=50),
):
    """최근 거래 내역."""
    return [_to_response(t) for t in svc.list_recent(db, membership.workspace_id, limit)]


@router.get("", response_model=Page[TransactionResponse])
def list_transactions(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    account_id: int | None = None,
    category_id: int | None = None,
    type: str | None = Query(None, pattern="^(income|expense)$"),
):
    items, total = svc.list_transactions(
        db, membership.workspace_id, page, size, from_, to, account_id, category_id, type
    )
    return Page(items=[_to_response(t) for t in items], total=total, page=page, size=size)


@router.post("", response_model=TransactionResponse, status_code=201)
def create_transaction(
    req: TransactionCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(None),
):
    """거래 등록 — 잔액 자동 갱신, Idempotency-Key로 중복 방지."""
    return _to_response(
        svc.create_transaction(db, membership.workspace_id, current_user, req, idem_key=idempotency_key)
    )


@router.get("/{txn_id}", response_model=TransactionResponse)
def get_transaction(
    txn_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return _to_response(svc.get_transaction(db, membership.workspace_id, txn_id))


@router.patch("/{txn_id}", response_model=TransactionResponse)
def update_transaction(
    req: TransactionUpdate,
    txn_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """거래 수정 — 기존 잔액 효과 상쇄 후 신규 반영(계좌·유형·금액 변경 모두 지원)."""
    return _to_response(svc.update_transaction(db, membership.workspace_id, current_user, txn_id, req))


@router.delete("/{txn_id}", status_code=204)
def delete_transaction(
    txn_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """거래 취소(소프트 삭제) — 잔액 효과 복구."""
    svc.delete_transaction(db, membership.workspace_id, current_user, txn_id)
