"""purchases / purchase_items / purchase_receipts 테이블 — 매입·발주 + 부분 입고.

상태 전이: draft(작성) → ordered(확정) → partially_received → received (언제든 cancelled 가능)
입고 확정 시 inventory_movements(in) + inventory.quantity 증가를 동일 트랜잭션으로 처리.
"""
import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import JSON, Date, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin


class PurchaseStatus(str, enum.Enum):
    DRAFT = "draft"
    ORDERED = "ordered"
    PARTIALLY_RECEIVED = "partially_received"
    RECEIVED = "received"
    CANCELLED = "cancelled"


class Purchase(Base, TimestampMixin):
    __tablename__ = "purchases"
    __table_args__ = (
        UniqueConstraint("workspace_id", "doc_no", name="uq_purchases_ws_docno"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    customer_id: Mapped[int] = mapped_column(ForeignKey("customers.id"), nullable=False)  # 공급처
    doc_no: Mapped[str] = mapped_column(String(50), nullable=False)
    order_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expected_date: Mapped[date | None] = mapped_column(Date, nullable=True)  # 입고 예정일
    status: Mapped[str] = mapped_column(
        String(20), default=PurchaseStatus.DRAFT.value, nullable=False, index=True
    )
    supply_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0, nullable=False)
    tax_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0, nullable=False)
    total_amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0, nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KRW", nullable=False)
    memo: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    created_by_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)

    supplier = relationship("Customer")
    items = relationship("PurchaseItem", back_populates="purchase", cascade="all, delete-orphan")
    receipts = relationship("PurchaseReceipt", back_populates="purchase")


class PurchaseItem(Base, TimestampMixin):
    __tablename__ = "purchase_items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    purchase_id: Mapped[int] = mapped_column(ForeignKey("purchases.id"), nullable=False, index=True)
    product_id: Mapped[int | None] = mapped_column(ForeignKey("products.id"), nullable=True)
    description: Mapped[str | None] = mapped_column(String(500), nullable=True)
    qty: Mapped[Decimal] = mapped_column(Numeric(15, 3), nullable=False)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    received_qty: Mapped[Decimal] = mapped_column(Numeric(15, 3), default=0, nullable=False)

    purchase = relationship("Purchase", back_populates="items")


class PurchaseReceipt(Base, TimestampMixin):
    """입고 내역 — 부분 입고 시마다 기록. items JSON에 품목별 입고 수량."""

    __tablename__ = "purchase_receipts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    purchase_id: Mapped[int] = mapped_column(ForeignKey("purchases.id"), nullable=False, index=True)
    received_date: Mapped[date] = mapped_column(Date, nullable=False)
    items: Mapped[dict] = mapped_column(JSON, default=list, nullable=False)  # [{purchase_item_id, qty}]
    memo: Mapped[str | None] = mapped_column(String(1000), nullable=True)

    purchase = relationship("Purchase", back_populates="receipts")
