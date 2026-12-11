"""거래처 API — /customers (X-Workspace-Id 헤더로 워크스페이스 지정)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import CustomerCreate, CustomerResponse, CustomerUpdate, Page
from app.services.b2b import customers as svc

router = APIRouter(prefix="/customers", tags=["customers"])

# 조회=멤버 전원(viewer+), 쓰기=member 이상 — 모듈 활성 체크 포함
CanRead = require_module("customers")
CanWrite = require_module("customers", MemberRole.MEMBER)


@router.get("", response_model=Page[CustomerResponse])
def list_customers(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    q: str | None = None,
    is_active: bool | None = None,
    type: str | None = Query(None, pattern="^(corp|individual)$"),
    relation: str | None = Query(None, pattern="^(customer|supplier|both)$"),
):
    items, total = svc.list_customers(db, membership.workspace_id, page, size, q, is_active, type, relation)
    return Page(items=items, total=total, page=page, size=size)


@router.post("", response_model=CustomerResponse, status_code=201)
def create_customer(
    req: CustomerCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.create_customer(db, membership.workspace_id, current_user, req)


@router.get("/{customer_id}", response_model=CustomerResponse)
def get_customer(
    customer_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return svc.get_customer(db, membership.workspace_id, customer_id)


@router.patch("/{customer_id}", response_model=CustomerResponse)
def update_customer(
    req: CustomerUpdate,
    customer_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.update_customer(db, membership.workspace_id, current_user, customer_id, req)


@router.delete("/{customer_id}", status_code=204)
def delete_customer(
    customer_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
) -> None:
    svc.delete_customer(db, membership.workspace_id, current_user, customer_id)
