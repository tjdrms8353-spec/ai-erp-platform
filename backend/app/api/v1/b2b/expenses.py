"""경비 API — /expenses, /expense-categories (X-Workspace-Id 헤더)."""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import (
    ExpenseCategoryCreate,
    ExpenseCategoryResponse,
    ExpenseCreate,
    ExpenseResponse,
    ExpenseUpdate,
    Page,
)
from app.services.b2b import expenses as svc

router = APIRouter(tags=["expenses"])

CanRead = require_module("expenses")
CanWrite = require_module("expenses", MemberRole.MEMBER)


# ── 경비 분류 ──────────────────────────────────────────

@router.get("/expense-categories", response_model=list[ExpenseCategoryResponse])
def list_categories(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return svc.list_categories(db, membership.workspace_id)


@router.post("/expense-categories", response_model=ExpenseCategoryResponse, status_code=201)
def create_category(
    req: ExpenseCategoryCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.create_category(db, membership.workspace_id, current_user, req.name)


# ── 경비 ──────────────────────────────────────────────

def _to_response(db: Session, expense) -> ExpenseResponse:
    resp = ExpenseResponse.model_validate(expense)
    resp.category_name = expense.category.name if expense.category else None
    if expense.customer_id:
        from app.db.models.b2b import Customer
        customer = db.get(Customer, expense.customer_id)
        resp.customer_name = customer.name if customer else None
    return resp


@router.get("/expenses/summary")
def expense_summary(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    category_id: int | None = None,
    q: str | None = None,
    customer_id: int | None = None,
):
    """필터 범위 전체 경비 합계 — 페이지가 아닌 조회 범위 기준 집계."""
    total, count = svc.summarize_expenses(db, membership.workspace_id, from_, to, category_id, q, customer_id)
    return {"total_amount": total, "count": count}


@router.get("/expenses", response_model=Page[ExpenseResponse])
def list_expenses(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
    category_id: int | None = None,
    q: str | None = None,
    customer_id: int | None = None,
):
    items, total = svc.list_expenses(db, membership.workspace_id, page, size, from_, to, category_id, q, customer_id)
    return Page(
        items=[_to_response(db, e) for e in items],
        total=total, page=page, size=size,
    )


@router.post("/expenses", response_model=ExpenseResponse, status_code=201)
def create_expense(
    req: ExpenseCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return _to_response(db, svc.create_expense(db, membership.workspace_id, current_user, req))


@router.get("/expenses/{expense_id}", response_model=ExpenseResponse)
def get_expense(
    expense_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return _to_response(db, svc.get_expense(db, membership.workspace_id, expense_id))


@router.patch("/expenses/{expense_id}", response_model=ExpenseResponse)
def update_expense(
    req: ExpenseUpdate,
    expense_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return _to_response(db, svc.update_expense(db, membership.workspace_id, current_user, expense_id, req))


@router.delete("/expenses/{expense_id}", status_code=204)
def delete_expense(
    expense_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
) -> None:
    svc.delete_expense(db, membership.workspace_id, current_user, expense_id)
