"""personal_accounts / personal_categories / personal_transactions — 개인 계좌·분류·수입지출.

잔액 정책:
- balance = initial_balance + 유효 수입 합계 - 유효 지출 합계 (거래 등록·수정·삭제 시 동일 트랜잭션 갱신)
- 개인 가계부 기록 특성상 음수 잔액 허용(모든 계좌 유형) — 미기록 거래·마이너스 통장 존재 가정
- card 유형은 결제수단 기록용 — 자산/부채 집계 시 별도 분류(카드 잔액·결제일 관리는 추후 확장)
"""
import enum
from datetime import date
from decimal import Decimal

from sqlalchemy import Boolean, Date, ForeignKey, Numeric, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin


class AccountType(str, enum.Enum):
    CASH = "cash"
    BANK = "bank"
    CARD = "card"


class PersonalAccount(Base, TimestampMixin):
    """개인 계좌 — 비활성(is_active=False) 계좌는 신규 거래 등록 차단."""

    __tablename__ = "personal_accounts"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    type: Mapped[str] = mapped_column(String(20), default=AccountType.BANK.value, nullable=False)
    initial_balance: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0, nullable=False)
    balance: Mapped[Decimal] = mapped_column(Numeric(15, 2), default=0, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    transactions = relationship("PersonalTransaction", back_populates="account")


class CategoryType(str, enum.Enum):
    INCOME = "income"
    EXPENSE = "expense"


class PersonalCategory(Base, TimestampMixin):
    """개인 분류 — workspace_id NULL이면 시스템 기본 분류(모든 PERSONAL 워크스페이스 공용).

    is_system 카테고리는 수정·비활성 불가, 사용자 정의만 관리 가능.
    """

    __tablename__ = "personal_categories"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int | None] = mapped_column(
        ForeignKey("workspaces.id"), nullable=True, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    type: Mapped[str] = mapped_column(String(10), nullable=False)  # income / expense
    is_system: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)


class TransactionType(str, enum.Enum):
    INCOME = "income"
    EXPENSE = "expense"


class PersonalTransaction(Base, TimestampMixin):
    """개인 수입·지출 — 등록·수정·삭제 시 account.balance를 동일 트랜잭션에서 갱신.

    document_id는 4단계 문서 파이프라인에서 영수증 등과 연결(FK는 후속 단계에서 추가).
    """

    __tablename__ = "personal_transactions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    account_id: Mapped[int] = mapped_column(ForeignKey("personal_accounts.id"), nullable=False, index=True)
    category_id: Mapped[int | None] = mapped_column(
        ForeignKey("personal_categories.id"), nullable=True
    )
    txn_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    type: Mapped[str] = mapped_column(String(10), nullable=False)  # income / expense
    amount: Mapped[Decimal] = mapped_column(Numeric(15, 2), nullable=False)
    payment_method: Mapped[str | None] = mapped_column(String(30), nullable=True)
    memo: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    document_id: Mapped[int | None] = mapped_column(nullable=True)

    account = relationship("PersonalAccount", back_populates="transactions")
    category = relationship("PersonalCategory")
