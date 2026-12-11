"""상품 API — /products (X-Workspace-Id 헤더로 워크스페이스 지정)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import Page, ProductCreate, ProductResponse, ProductUpdate
from app.services.b2b import products as svc

router = APIRouter(prefix="/products", tags=["products"])

CanRead = require_module("products")
CanWrite = require_module("products", MemberRole.MEMBER)


@router.get("", response_model=Page[ProductResponse])
def list_products(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    q: str | None = None,
    category: str | None = None,
):
    items, total = svc.list_products(db, membership.workspace_id, page, size, q, category)
    return Page(items=items, total=total, page=page, size=size)


@router.post("", response_model=ProductResponse, status_code=201)
def create_product(
    req: ProductCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.create_product(db, membership.workspace_id, current_user, req)


@router.get("/{product_id}", response_model=ProductResponse)
def get_product(
    product_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return svc.get_product(db, membership.workspace_id, product_id)


@router.patch("/{product_id}", response_model=ProductResponse)
def update_product(
    req: ProductUpdate,
    product_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.update_product(db, membership.workspace_id, current_user, product_id, req)


@router.delete("/{product_id}", status_code=204)
def delete_product(
    product_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
) -> None:
    svc.delete_product(db, membership.workspace_id, current_user, product_id)
