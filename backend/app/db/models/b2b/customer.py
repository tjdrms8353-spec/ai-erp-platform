"""customers 테이블 — 거래처(매출 고객 + 매입 공급처 겸용)."""
import enum

from sqlalchemy import Boolean, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin


class CustomerType(str, enum.Enum):
    CORP = "corp"
    INDIVIDUAL = "individual"


class Customer(Base, TimestampMixin):
    __tablename__ = "customers"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str] = mapped_column(String(20), default=CustomerType.CORP.value, nullable=False)
    biz_no: Mapped[str | None] = mapped_column(String(20), nullable=True)
    ceo: Mapped[str | None] = mapped_column(String(100), nullable=True)
    email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(50), nullable=True)
    address: Mapped[str | None] = mapped_column(String(500), nullable=True)
    memo: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    # 거래 관계 역할: customer/supplier/both. NULL=레거시(이력 불명확 — 양쪽 거래 허용)
    relation: Mapped[str | None] = mapped_column(String(20), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
