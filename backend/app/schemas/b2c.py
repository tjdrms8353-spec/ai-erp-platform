"""B2C 개인 관리 스키마 — 계좌/거래/분류/일정/할일/문서함."""
from datetime import date, datetime
from decimal import Decimal

from pydantic import BaseModel, Field


# ── 계좌 ──────────────────────────────────────────────

class AccountCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    type: str = Field(default="bank", pattern="^(cash|bank|card)$")
    initial_balance: Decimal = Field(default=0)


class AccountUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None


class AccountResponse(BaseModel):
    id: int
    name: str
    type: str
    initial_balance: Decimal
    balance: Decimal
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class BalanceSummary(BaseModel):
    """계좌 유형별 잔액 집계 — card는 결제수단이라 자산 합계에서 분리."""

    by_type: dict[str, Decimal]
    asset_total: Decimal  # cash + bank 만 합산
    card_balance_total: Decimal


# ── 분류 ──────────────────────────────────────────────

class CategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    type: str = Field(pattern="^(income|expense)$")


class CategoryUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=100)
    is_active: bool | None = None


class CategoryResponse(BaseModel):
    id: int
    name: str
    type: str
    is_system: bool
    is_active: bool

    model_config = {"from_attributes": True}


# ── 거래 ──────────────────────────────────────────────

class TransactionCreate(BaseModel):
    account_id: int
    category_id: int | None = None
    txn_date: date
    type: str = Field(pattern="^(income|expense)$")
    amount: Decimal = Field(gt=0)
    payment_method: str | None = Field(default=None, max_length=30)
    memo: str | None = Field(default=None, max_length=2000)


class TransactionUpdate(BaseModel):
    account_id: int | None = None
    category_id: int | None = None
    txn_date: date | None = None
    type: str | None = Field(default=None, pattern="^(income|expense)$")
    amount: Decimal | None = Field(default=None, gt=0)
    payment_method: str | None = Field(default=None, max_length=30)
    memo: str | None = Field(default=None, max_length=2000)


class TransactionResponse(BaseModel):
    id: int
    account_id: int
    account_name: str | None = None
    category_id: int | None
    category_name: str | None = None
    txn_date: date
    type: str
    amount: Decimal
    payment_method: str | None
    memo: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── 소비 집계 ─────────────────────────────────────────

class PeriodSummary(BaseModel):
    income_total: Decimal
    expense_total: Decimal
    net_income: Decimal


class CategorySpend(BaseModel):
    category_id: int | None
    category_name: str
    total: Decimal
    ratio: float  # 전체 대비 비율(0~1)


class MonthlyTrend(BaseModel):
    month: str  # YYYY-MM
    income: Decimal
    expense: Decimal


# ── 일정 ──────────────────────────────────────────────

class ScheduleCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    start_at: datetime
    end_at: datetime | None = None
    all_day: bool = False
    memo: str | None = Field(default=None, max_length=1000)


class ScheduleUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    start_at: datetime | None = None
    end_at: datetime | None = None
    all_day: bool | None = None
    memo: str | None = Field(default=None, max_length=1000)


class ScheduleResponse(BaseModel):
    id: int
    title: str
    description: str | None
    start_at: datetime
    end_at: datetime | None
    all_day: bool
    memo: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── 할 일 ─────────────────────────────────────────────

class TodoCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    due_date: date | None = None
    priority: str = Field(default="normal", pattern="^(low|normal|high)$")


class TodoUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=2000)
    due_date: date | None = None
    priority: str | None = Field(default=None, pattern="^(low|normal|high)$")


class TodoResponse(BaseModel):
    id: int
    title: str
    description: str | None
    due_date: date | None
    status: str
    priority: str
    completed_at: datetime | None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── 문서함 ────────────────────────────────────────────

class PersonalDocCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    doc_category: str | None = Field(default=None, max_length=50)
    doc_date: date | None = None
    description: str | None = Field(default=None, max_length=2000)
    tags: list[str] = Field(default_factory=list, max_length=20)
    expires_at: date | None = None
    file_id: int | None = None  # 공통 업로드 파일 연결(같은 워크스페이스 파일만 허용)


class PersonalDocUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    doc_category: str | None = Field(default=None, max_length=50)
    doc_date: date | None = None
    description: str | None = Field(default=None, max_length=2000)
    tags: list[str] | None = Field(default=None, max_length=20)
    expires_at: date | None = None
    file_id: int | None = None  # 파일 연결/해제(None 미지정 시 변경 없음 — 해제는 서비스 정책 참조)


class PersonalDocResponse(BaseModel):
    id: int
    file_id: int | None
    title: str
    doc_category: str | None
    doc_date: date | None
    description: str | None
    tags: list[str]
    expires_at: date | None
    created_at: datetime

    model_config = {"from_attributes": True}
