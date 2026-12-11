"""매출 API — /sales (X-Workspace-Id 헤더로 워크스페이스 지정).

조회=viewer+, 생성/수정/확정/취소/수금/출고=member+.
"""
from datetime import date

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import (
    Page,
    PaymentCreate,
    PaymentResponse,
    ReceivableItem,
    ReceivableSummary,
    SaleCreate,
    SaleHistoryItem,
    SaleResponse,
    SaleUpdate,
)
from app.services.b2b import sales as svc

router = APIRouter(prefix="/sales", tags=["sales"])

CanRead = require_module("sales")
CanWrite = require_module("sales", MemberRole.MEMBER)


def _to_response(sale, customer_name: str | None = None) -> SaleResponse:
    resp = SaleResponse.model_validate(sale)
    resp.customer_name = customer_name or (
        sale.customer.name if getattr(sale, "customer", None) else None
    )
    return resp


# 정적 경로를 /{sale_id}보다 먼저 등록해야 한다
@router.get("/receivables", response_model=Page[ReceivableItem])
def list_receivables(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
):
    """미수금 목록 — receivable > 0인 매출."""
    items, total = svc.list_receivables(db, membership.workspace_id, page, size)
    return Page(
        items=[
            ReceivableItem(
                sale_id=s.id, doc_no=s.doc_no, customer_id=s.customer_id,
                customer_name=s.customer.name if s.customer else None,
                total_amount=s.total_amount, paid_amount=s.paid_amount,
                receivable_amount=s.receivable_amount, due_date=s.due_date,
            )
            for s in items
        ],
        total=total, page=page, size=size,
    )


@router.get("/receivables/by-customer", response_model=list[ReceivableSummary])
def receivables_by_customer(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """거래처별 미수금 집계."""
    return svc.receivables_by_customer(db, membership.workspace_id)


@router.get("", response_model=Page[SaleResponse])
def list_sales(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    customer_id: int | None = None,
    status: str | None = None,
):
    items, total = svc.list_sales(
        db, membership.workspace_id, page, size, from_, to, customer_id, status
    )
    return Page(
        items=[_to_response(s) for s in items],
        total=total, page=page, size=size,
    )


@router.post("", response_model=SaleResponse, status_code=201)
def create_sale(
    req: SaleCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """견적 생성 — 금액은 서버에서 계산, doc_no 미지정 시 자동 채번."""
    return _to_response(svc.create_sale(db, membership.workspace_id, current_user, req))


@router.get("/{sale_id}", response_model=SaleResponse)
def get_sale(
    sale_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return _to_response(svc.get_sale(db, membership.workspace_id, sale_id))


@router.patch("/{sale_id}", response_model=SaleResponse)
def update_sale(
    req: SaleUpdate,
    sale_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """견적 수정 — quote 상태에서만 가능."""
    return _to_response(svc.update_sale(db, membership.workspace_id, current_user, sale_id, req))


@router.post("/{sale_id}/issue", response_model=SaleResponse)
def issue_sale(
    sale_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """매출 확정 — quote → issued. 중복 확정 차단."""
    return _to_response(svc.issue_sale(db, membership.workspace_id, current_user, sale_id))


@router.post("/{sale_id}/cancel", response_model=SaleResponse)
def cancel_sale(
    sale_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """매출 취소 — 수금/출고 이력 있으면 409 차단."""
    return _to_response(svc.cancel_sale(db, membership.workspace_id, current_user, sale_id))


@router.get("/{sale_id}/history", response_model=list[SaleHistoryItem])
def sale_history(
    sale_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """매출 처리 이력(감사 로그 기반)."""
    return [
        SaleHistoryItem(action=a.action, summary=a.summary, user_id=a.user_id, created_at=a.created_at)
        for a in svc.sale_history(db, membership.workspace_id, sale_id)
    ]


@router.get("/{sale_id}/payments", response_model=list[PaymentResponse])
def list_payments(
    sale_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return svc.list_payments(db, membership.workspace_id, sale_id)


@router.post("/{sale_id}/payments", response_model=PaymentResponse, status_code=201)
def add_payment(
    req: PaymentCreate,
    sale_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(None),
):
    """수금 등록 — 부분 입금 지원. Idempotency-Key 헤더로 중복 방지."""
    return svc.add_payment(
        db, membership.workspace_id, current_user, sale_id, req, idem_key=idempotency_key
    )


@router.post("/{sale_id}/ship", response_model=SaleResponse)
def ship_sale(
    sale_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(None),
):
    """매출 출고 — issued 이후 1회, 연결 상품 재고 차감(실패 시 전체 롤백)."""
    return _to_response(
        svc.ship_sale(db, membership.workspace_id, current_user, sale_id, idem_key=idempotency_key)
    )
