"""expenses / expense_categories 테이블 — 경비/지출."""
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin


class ExpenseCategory(Base, TimestampMixin):
    """경비 분류 — workspace_id NULL이면 시스템 기본 분류(모든 워크스페이스 공용)."""

    __tablename__ = "expense_categories"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int | None] = mapped_column(
        ForeignKey("workspaces.id"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class Expense(Base, TimestampMixin):
    __tablename__ = "expenses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    category_id: Mapped[int] = mapped_column(ForeignKey("expense_categories.id"), nullable=False)
    expense_date: Mapped[date] = mapped_column(Date, nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="KRW", nullable=False)
    payee: Mapped[str | None] = mapped_column(String(200), nullable=True)  # 지급처
    payment_method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    memo: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    # 선택적 거래처 참조 — 매입과 별개의 비용 연결. 동일 비용 이중 등록 방지는 사용자 책임 범위
    customer_id: Mapped[int | None] = mapped_column(ForeignKey("customers.id"), nullable=True, index=True)
    # 문서 파이프라인(4단계)에서 영수증 문서와 연결. documents 테이블 미구현이므로 FK 제약은 후속 단계에서 추가
    receipt_document_id: Mapped[int | None] = mapped_column(nullable=True)

    category = relationship("ExpenseCategory")
