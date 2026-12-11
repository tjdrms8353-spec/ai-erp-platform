"""개인 분류 API — /categories (PERSONAL 전용, transactions 모듈 소속)."""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2c import CategoryCreate, CategoryResponse, CategoryUpdate
from app.services.b2c import categories as svc

router = APIRouter(prefix="/categories", tags=["personal-categories"])

CanRead = require_module("transactions")
CanWrite = require_module("transactions", MemberRole.MEMBER)


@router.get("", response_model=list[CategoryResponse])
def list_categories(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    type: str | None = Query(None, pattern="^(income|expense)$"),
):
    """분류 목록 — 시스템 기본 분류(최초 조회 시 자동 시드) + 사용자 정의."""
    return svc.list_categories(db, membership.workspace_id, type)


@router.post("", response_model=CategoryResponse, status_code=201)
def create_category(
    req: CategoryCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.create_category(db, membership.workspace_id, current_user, req)


@router.patch("/{category_id}", response_model=CategoryResponse)
def update_category(
    req: CategoryUpdate,
    category_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """사용자 정의 분류만 수정 가능 — 시스템 분류는 422."""
    return svc.update_category(db, membership.workspace_id, current_user, category_id, req)
