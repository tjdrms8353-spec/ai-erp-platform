"""products 테이블 — 상품."""
from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin


class Product(Base, TimestampMixin):
    __tablename__ = "products"
    __table_args__ = (
        UniqueConstraint("workspace_id", "sku", name="uq_product_ws_sku"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    sku: Mapped[str] = mapped_column(String(50), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    category: Mapped[str | None] = mapped_column(String(100), nullable=True)
    unit: Mapped[str | None] = mapped_column(String(20), nullable=True)  # 개, EA, kg 등
    price: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0, nullable=False)  # 판매 단가
    cost: Mapped[Decimal | None] = mapped_column(Numeric(15, 2), nullable=True)  # 원가
    safety_stock: Mapped[int] = mapped_column(default=0, nullable=False)  # 안전재고
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # 재고 관리 여부 — False면 서비스성 상품으로 입출고 시 수량/변동 이력을 만들지 않음
    track_inventory: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
