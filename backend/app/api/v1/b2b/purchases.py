"""매입 API — /purchases (X-Workspace-Id 헤더로 워크스페이스 지정).

조회=viewer+, 생성/수정/확정/취소/입고=member+.
"""
from datetime import date
from decimal import Decimal

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import (
    Page,
    PurchaseCreate,
    PurchaseResponse,
    PurchaseUpdate,
    ReceiptCreate,
    ReceiptResponse,
    SaleHistoryItem,
)
from app.services.b2b import purchases as svc

router = APIRouter(prefix="/purchases", tags=["purchases"])

CanRead = require_module("purchases")
CanWrite = require_module("purchases", MemberRole.MEMBER)


def _to_response(purchase) -> PurchaseResponse:
    resp = PurchaseResponse.model_validate(purchase)
    resp.supplier_name = purchase.supplier.name if getattr(purchase, "supplier", None) else None
    for item in resp.items:
        item.remaining_qty = item.qty - item.received_qty
    return resp


# 정적 경로를 /{purchase_id}보다 먼저 등록
@router.get("/pending", response_model=Page[PurchaseResponse])
def list_pending(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
):
    """미입고 발주 목록 — ordered/partially_received, 입고 예정일순."""
    items, total = svc.list_pending(db, membership.workspace_id, page, size)
    return Page(items=[_to_response(p) for p in items], total=total, page=page, size=size)


@router.get("", response_model=Page[PurchaseResponse])
def list_purchases(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    customer_id: int | None = None,
    status: str | None = None,
):
    items, total = svc.list_purchases(
        db, membership.workspace_id, page, size, from_, to, customer_id, status
    )
    return Page(items=[_to_response(p) for p in items], total=total, page=page, size=size)


@router.post("", response_model=PurchaseResponse, status_code=201)
def create_purchase(
    req: PurchaseCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """발주서(draft) 생성 — 금액 서버 계산, doc_no 자동 채번."""
    return _to_response(svc.create_purchase(db, membership.workspace_id, current_user, req))


@router.get("/{purchase_id}", response_model=PurchaseResponse)
def get_purchase(
    purchase_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return _to_response(svc.get_purchase(db, membership.workspace_id, purchase_id))


@router.patch("/{purchase_id}", response_model=PurchaseResponse)
def update_purchase(
    req: PurchaseUpdate,
    purchase_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """발주서 수정 — draft 상태에서만 가능."""
    return _to_response(
        svc.update_purchase(db, membership.workspace_id, current_user, purchase_id, req)
    )


@router.post("/{purchase_id}/confirm", response_model=PurchaseResponse)
def confirm_purchase(
    purchase_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """발주 확정 — draft → ordered. 중복 확정 차단."""
    return _to_response(svc.confirm_purchase(db, membership.workspace_id, current_user, purchase_id))


@router.post("/{purchase_id}/cancel", response_model=PurchaseResponse)
def cancel_purchase(
    purchase_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """발주 취소 — 입고 이력 있으면 409 차단."""
    return _to_response(svc.cancel_purchase(db, membership.workspace_id, current_user, purchase_id))


@router.get("/{purchase_id}/history", response_model=list[SaleHistoryItem])
def purchase_history(
    purchase_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """발주·입고 처리 이력(감사 로그 기반)."""
    return [
        SaleHistoryItem(action=a.action, summary=a.summary, user_id=a.user_id, created_at=a.created_at)
        for a in svc.purchase_history(db, membership.workspace_id, purchase_id)
    ]


@router.get("/{purchase_id}/receipts", response_model=list[ReceiptResponse])
def list_receipts(
    purchase_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return svc.list_receipts(db, membership.workspace_id, purchase_id)


@router.post("/{purchase_id}/receipts", response_model=ReceiptResponse, status_code=201)
def receive(
    req: ReceiptCreate,
    purchase_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(None),
):
    """입고 등록 — 부분/전체 입고, 재고 자동 증가. Idempotency-Key로 중복 방지."""
    return svc.receive(
        db, membership.workspace_id, current_user, purchase_id, req, idem_key=idempotency_key
    )
