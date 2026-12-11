"""재고 API — /inventory (X-Workspace-Id 헤더).

조회=viewer+, 수동 조정=member+. 출고는 /sales/{id}/ship에서 처리한다.
"""
from datetime import date

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.b2b import Product
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import AdjustmentCreate, InventoryResponse, MovementResponse, Page
from app.services.b2b import inventory as svc

router = APIRouter(prefix="/inventory", tags=["inventory"])

CanRead = require_module("inventory")
CanWrite = require_module("inventory", MemberRole.MEMBER)


# 정적 경로를 /{product_id}보다 먼저 등록
@router.get("/movements", response_model=Page[MovementResponse])
def list_movements(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    product_id: int | None = None,
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
):
    """재고 변동 이력 — 상품·날짜 필터."""
    items, total = svc.list_movements(db, membership.workspace_id, page, size, product_id, from_, to)
    products = {p.id: p for p in db.query(Product).filter(
        Product.id.in_({m.product_id for m in items}) if items else False
    )}
    return Page(
        items=[
            MovementResponse(
                id=m.id, product_id=m.product_id,
                sku=products[m.product_id].sku if m.product_id in products else None,
                product_name=products[m.product_id].name if m.product_id in products else None,
                movement_type=m.movement_type, qty=m.qty,
                ref_type=m.ref_type, ref_id=m.ref_id,
                moved_at=m.moved_at, by_user_id=m.by_user_id,
            )
            for m in items
        ],
        total=total, page=page, size=size,
    )


@router.post("/adjustments", response_model=MovementResponse, status_code=201)
def adjust_stock(
    req: AdjustmentCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(None),
):
    """수동 재고 조정 — 사유 필수, Idempotency-Key로 중복 방지."""
    return svc.adjust_stock(db, membership.workspace_id, current_user, req, idem_key=idempotency_key)


@router.get("", response_model=list[InventoryResponse])
def list_inventory(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """상품별·위치별 재고 현황."""
    return svc.list_inventory(db, membership.workspace_id)


@router.get("/{product_id}", response_model=list[InventoryResponse])
def get_product_stock(
    product_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """상품별 재고(위치별)."""
    return svc.get_product_stock(db, membership.workspace_id, product_id)
