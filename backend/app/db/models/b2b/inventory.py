"""inventory / inventory_movements 테이블 — 재고와 입출고 이력.

재고 무결성:
- inventory.quantity >= 0 (DB CHECK + 서비스 계층 사전 검증 이중 방어)
- 모든 재고 변동은 movements에 기록하고 동일 트랜잭션으로 quantity 갱신
- 출고/차감은 idempotency_key로 중복 처리 방지
"""
import enum
from datetime import datetime
from decimal import Decimal

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin, _utcnow


class Inventory(Base, TimestampMixin):
    __tablename__ = "inventory"
    __table_args__ = (
        UniqueConstraint("workspace_id", "product_id", "location", name="uq_inventory_ws_prod_loc"),
        # TiDB는 CHECK를 파싱만 하고 강제하지 않음 — 서비스 계층 검증도 유지
        CheckConstraint("quantity >= 0", name="ck_inventory_quantity_nonneg"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(15, 3), default=0, nullable=False)
    location: Mapped[str] = mapped_column(String(100), default="기본", nullable=False)


class MovementType(str, enum.Enum):
    IN = "in"
    OUT = "out"
    ADJUST = "adjust"


class InventoryMovement(Base, TimestampMixin):
    __tablename__ = "inventory_movements"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    product_id: Mapped[int] = mapped_column(ForeignKey("products.id"), nullable=False, index=True)
    movement_type: Mapped[str] = mapped_column(String(10), nullable=False)
    qty: Mapped[Decimal] = mapped_column(Numeric(15, 3), nullable=False)
    ref_type: Mapped[str | None] = mapped_column(String(30), nullable=True)  # purchase_receipt, adjustment 등
    ref_id: Mapped[int | None] = mapped_column(nullable=True)
    moved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False, index=True
    )
    by_user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    memo: Mapped[str | None] = mapped_column(String(500), nullable=True)  # 조정 사유 등
    # 중복 차감/입고 방지 — 동일 키 재처리 시 무시
    idempotency_key: Mapped[str | None] = mapped_column(String(128), unique=True, nullable=True)
