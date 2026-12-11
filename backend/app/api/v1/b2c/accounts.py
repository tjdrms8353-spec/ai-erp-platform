"""개인 계좌 API — /accounts (PERSONAL 워크스페이스 전용)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import Page
from app.schemas.b2c import (
    AccountCreate,
    AccountResponse,
    AccountUpdate,
    BalanceSummary,
    TransactionResponse,
)
from app.services.b2c import accounts as svc
from app.services.b2c import transactions as txn_svc

router = APIRouter(prefix="/accounts", tags=["personal-accounts"])

CanRead = require_module("accounts")
CanWrite = require_module("accounts", MemberRole.MEMBER)


def _txn_response(txn) -> TransactionResponse:
    resp = TransactionResponse.model_validate(txn)
    resp.account_name = txn.account.name if getattr(txn, "account", None) else None
    resp.category_name = txn.category.name if getattr(txn, "category", None) else None
    return resp


@router.get("/balance-summary", response_model=BalanceSummary)
def balance_summary(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """유형별 잔액 집계 — cash+bank=자산 합계, card는 별도(부채 성격)."""
    return svc.balance_summary(db, membership.workspace_id)


@router.get("", response_model=list[AccountResponse])
def list_accounts(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    include_inactive: bool = Query(False),
):
    return svc.list_accounts(db, membership.workspace_id, include_inactive)


@router.post("", response_model=AccountResponse, status_code=201)
def create_account(
    req: AccountCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.create_account(db, membership.workspace_id, current_user, req)


@router.get("/{account_id}", response_model=AccountResponse)
def get_account(
    account_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return svc.get_account(db, membership.workspace_id, account_id)


@router.patch("/{account_id}", response_model=AccountResponse)
def update_account(
    req: AccountUpdate,
    account_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """계좌 수정 — 이름·비활성화만(잔액은 거래로만 변경)."""
    return svc.update_account(db, membership.workspace_id, current_user, account_id, req)


@router.get("/{account_id}/transactions", response_model=Page[TransactionResponse])
def account_transactions(
    account_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
):
    """계좌별 거래 내역."""
    items, total = txn_svc.account_transactions(db, membership.workspace_id, account_id, page, size)
    return Page(items=[_txn_response(t) for t in items], total=total, page=page, size=size)
