"""경비(expenses) · 경비 분류(expense_categories) 서비스.

분류는 시스템 기본(workspace_id NULL) + 워크스페이스 사용자 정의를 함께 사용한다.
"""
from datetime import date, datetime, timezone

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.exceptions import AppError
from app.db.models.b2b import Customer, Expense, ExpenseCategory
from app.db.models.core import User
from app.schemas.b2b import ExpenseCreate, ExpenseUpdate
from app.services.b2b.common import apply_updates, paginate


def _get_category(db: Session, workspace_id: int, category_id: int) -> ExpenseCategory:
    """사용 가능한 분류인지 검증 — 시스템(ws NULL) 또는 동일 워크스페이스."""
    category = db.scalar(
        select(ExpenseCategory).where(
            ExpenseCategory.id == category_id,
            ExpenseCategory.deleted_at.is_(None),
            or_(
                ExpenseCategory.workspace_id.is_(None),
                ExpenseCategory.workspace_id == workspace_id,
            ),
        )
    )
    if not category:
        raise ValidationAppError("사용할 수 없는 경비 분류입니다")
    return category


SYSTEM_CATEGORIES = [
    "사무용품", "교통비", "식비", "통신비", "임대료", "인건비", "소모품비", "기타",
]


def ensure_system_categories(db: Session) -> None:
    """시스템 기본 경비 분류가 없으면 생성한다(지연 시드, 멱등)."""
    exists = db.scalar(
        select(ExpenseCategory).where(ExpenseCategory.is_system.is_(True)).limit(1)
    )
    if exists:
        return
    for name in SYSTEM_CATEGORIES:
        db.add(ExpenseCategory(workspace_id=None, name=name, is_system=True))
    db.commit()


def list_categories(db: Session, workspace_id: int) -> list[ExpenseCategory]:
    """시스템 기본 분류 + 워크스페이스 분류."""
    ensure_system_categories(db)
    return list(
        db.scalars(
            select(ExpenseCategory).where(
                ExpenseCategory.deleted_at.is_(None),
                or_(
                    ExpenseCategory.workspace_id.is_(None),
                    ExpenseCategory.workspace_id == workspace_id,
                ),
            ).order_by(ExpenseCategory.is_system.desc(), ExpenseCategory.id)
        ).all()
    )


def create_category(db: Session, workspace_id: int, actor: User, name: str) -> ExpenseCategory:
    category = ExpenseCategory(workspace_id=workspace_id, name=name, is_system=False)
    db.add(category)
    db.flush()
    write_audit(
        db, "expense_category.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="expense_category", entity_id=category.id, summary={"name": name},
    )
    db.commit()
    db.refresh(category)
    return category


def _validate_customer(db: Session, workspace_id: int, customer_id: int) -> None:
    """경비-거래처 연결 검증 — 같은 워크스페이스 거래처만 허용."""
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.workspace_id == workspace_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer:
        raise AppError(
            detail="같은 워크스페이스의 거래처만 연결할 수 있습니다",
            code="INVALID_REFERENCE", status_code=422)


def _get(db: Session, workspace_id: int, expense_id: int) -> Expense:
    expense = db.scalar(
        select(Expense).where(
            Expense.id == expense_id,
            Expense.workspace_id == workspace_id,
            Expense.deleted_at.is_(None),
        )
    )
    if not expense:
        raise NotFoundError("경비를 찾을 수 없습니다")
    return expense


def _apply_filters(stmt, workspace_id: int, from_date, to_date, category_id, q, customer_id=None):
    stmt = stmt.where(
        Expense.workspace_id == workspace_id, Expense.deleted_at.is_(None)
    )
    if from_date:
        stmt = stmt.where(Expense.expense_date >= from_date)
    if to_date:
        stmt = stmt.where(Expense.expense_date <= to_date)
    if category_id:
        stmt = stmt.where(Expense.category_id == category_id)
    if q:
        stmt = stmt.where(or_(Expense.payee.contains(q), Expense.memo.contains(q)))
    if customer_id:
        stmt = stmt.where(Expense.customer_id == customer_id)
    return stmt


def list_expenses(db: Session, workspace_id: int, page: int, size: int,
                  from_date: date | None = None, to_date: date | None = None,
                  category_id: int | None = None, q: str | None = None,
                  customer_id: int | None = None):
    stmt = _apply_filters(select(Expense), workspace_id, from_date, to_date, category_id, q, customer_id)
    stmt = stmt.order_by(Expense.expense_date.desc(), Expense.id.desc())
    return paginate(db, stmt, page, size)


def summarize_expenses(db: Session, workspace_id: int,
                       from_date: date | None = None, to_date: date | None = None,
                       category_id: int | None = None, q: str | None = None,
                       customer_id: int | None = None):
    """필터 범위 전체의 경비 합계·건수 — 페이지가 아닌 조회 범위 기준."""
    stmt = _apply_filters(
        select(func.coalesce(func.sum(Expense.amount), 0), func.count(Expense.id)),
        workspace_id, from_date, to_date, category_id, q, customer_id,
    )
    total, count = db.execute(stmt).one()
    return total, count


def get_expense(db: Session, workspace_id: int, expense_id: int) -> Expense:
    return _get(db, workspace_id, expense_id)


def create_expense(db: Session, workspace_id: int, actor: User, req: ExpenseCreate) -> Expense:
    _get_category(db, workspace_id, req.category_id)
    if req.customer_id is not None:
        _validate_customer(db, workspace_id, req.customer_id)
    expense = Expense(workspace_id=workspace_id, **req.model_dump())
    db.add(expense)
    db.flush()
    write_audit(
        db, "expense.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="expense", entity_id=expense.id,
        summary={"amount": str(expense.amount), "category_id": expense.category_id},
    )
    db.commit()
    db.refresh(expense)
    return expense


def update_expense(db: Session, workspace_id: int, actor: User,
                   expense_id: int, req: ExpenseUpdate) -> Expense:
    expense = _get(db, workspace_id, expense_id)
    data = req.model_dump(exclude_unset=True)
    if data.get("category_id") is not None:
        _get_category(db, workspace_id, data["category_id"])
    if data.get("customer_id") is not None:
        _validate_customer(db, workspace_id, data["customer_id"])
    changes = apply_updates(expense, data)
    db.add(expense)
    write_audit(
        db, "expense.update", workspace_id=workspace_id, user_id=actor.id,
        entity_type="expense", entity_id=expense.id,
        summary={k: str(v) for k, v in changes.items()},
    )
    db.commit()
    db.refresh(expense)
    return expense


def delete_expense(db: Session, workspace_id: int, actor: User, expense_id: int) -> None:
    expense = _get(db, workspace_id, expense_id)
    expense.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(expense)
    write_audit(
        db, "expense.delete", workspace_id=workspace_id, user_id=actor.id,
        entity_type="expense", entity_id=expense.id,
    )
    db.commit()
