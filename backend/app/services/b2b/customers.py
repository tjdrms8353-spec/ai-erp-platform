"""거래처(customers) 서비스 — CRUD + 워크스페이스 격리."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError, NotFoundError
from app.db.models.b2b import Customer, Expense, Purchase, Sale
from app.db.models.core import User
from app.schemas.b2b import CustomerCreate, CustomerUpdate
from app.services.b2b.common import apply_updates, paginate


def _get(db: Session, workspace_id: int, customer_id: int) -> Customer:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.workspace_id == workspace_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer:
        raise NotFoundError("거래처를 찾을 수 없습니다")
    return customer


def list_customers(db: Session, workspace_id: int, page: int, size: int,
                   q: str | None = None, is_active: bool | None = None,
                   type_: str | None = None, relation: str | None = None):
    stmt = select(Customer).where(
        Customer.workspace_id == workspace_id, Customer.deleted_at.is_(None)
    )
    if q:
        stmt = stmt.where(Customer.name.contains(q))
    if is_active is not None:
        stmt = stmt.where(Customer.is_active == is_active)
    if type_:
        stmt = stmt.where(Customer.type == type_)
    if relation:
        # 레거시(NULL)는 양쪽 거래가 가능했으므로 customer/supplier 조회 시 포함
        if relation in ("customer", "supplier"):
            stmt = stmt.where(Customer.relation.in_([relation, "both"]) | Customer.relation.is_(None))
        else:
            stmt = stmt.where(Customer.relation == relation)
    stmt = stmt.order_by(Customer.id)
    return paginate(db, stmt, page, size)


def get_customer(db: Session, workspace_id: int, customer_id: int) -> Customer:
    return _get(db, workspace_id, customer_id)


def create_customer(db: Session, workspace_id: int, actor: User, req: CustomerCreate) -> Customer:
    customer = Customer(workspace_id=workspace_id, **req.model_dump())
    db.add(customer)
    db.flush()
    write_audit(
        db, "customer.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="customer", entity_id=customer.id, summary={"name": customer.name},
    )
    db.commit()
    db.refresh(customer)
    return customer


def _validate_relation_change(db: Session, customer_id: int, new_relation: str) -> None:
    """역할 변경 보호 — 기존 거래 이력과 충돌하는 역할로 변경할 수 없다."""
    if new_relation == "supplier":
        has_sales = db.scalar(select(Sale.id).where(Sale.customer_id == customer_id).limit(1))
        if has_sales:
            raise AppError(
                detail="매출 이력이 있는 거래처는 공급업체 전용으로 변경할 수 없습니다",
                code="CUSTOMER_ROLE_CONFLICT", status_code=409)
    if new_relation == "customer":
        has_purchases = db.scalar(select(Purchase.id).where(Purchase.customer_id == customer_id).limit(1))
        if has_purchases:
            raise AppError(
                detail="매입 이력이 있는 거래처는 고객사 전용으로 변경할 수 없습니다",
                code="CUSTOMER_ROLE_CONFLICT", status_code=409)


def update_customer(db: Session, workspace_id: int, actor: User,
                    customer_id: int, req: CustomerUpdate) -> Customer:
    customer = _get(db, workspace_id, customer_id)
    data = req.model_dump(exclude_unset=True)
    if "relation" in data and data["relation"] and data["relation"] != customer.relation:
        _validate_relation_change(db, customer_id, data["relation"])
    changes = apply_updates(customer, data)
    db.add(customer)
    write_audit(
        db, "customer.update", workspace_id=workspace_id, user_id=actor.id,
        entity_type="customer", entity_id=customer.id, summary=changes,
    )
    db.commit()
    db.refresh(customer)
    return customer


def delete_customer(db: Session, workspace_id: int, actor: User, customer_id: int) -> None:
    """소프트 삭제 — 매출·매입 이력이 있는 거래처는 참조 보호를 위해 차단(비활성화로 대체)."""
    customer = _get(db, workspace_id, customer_id)
    has_sales = db.scalar(
        select(Sale.id).where(Sale.customer_id == customer_id).limit(1)
    )
    has_purchases = db.scalar(
        select(Purchase.id).where(Purchase.customer_id == customer_id).limit(1)
    )
    has_expenses = db.scalar(
        select(Expense.id).where(Expense.customer_id == customer_id).limit(1)
    )
    if has_sales or has_purchases or has_expenses:
        raise AppError(
            detail="매출 또는 매입 이력이 있는 거래처는 삭제할 수 없습니다. 비활성화를 이용해주세요.",
            code="CUSTOMER_HAS_TRANSACTIONS",
            status_code=409,
        )
    customer.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    customer.is_active = False
    db.add(customer)
    write_audit(
        db, "customer.delete", workspace_id=workspace_id, user_id=actor.id,
        entity_type="customer", entity_id=customer.id,
    )
    db.commit()
