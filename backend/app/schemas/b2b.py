"""B2B ERP 요청/응답 스키마 — 거래처, 상품, 재고, 경비, 매출, 수금."""
from datetime import date, datetime
from decimal import Decimal
from typing import Generic, TypeVar

from pydantic import BaseModel, Field

T = TypeVar("T")


class Page(BaseModel, Generic[T]):
    """공통 페이지네이션 응답 — API_SPEC: {items, total, page, size}."""

    items: list[T]
    total: int
    page: int
    size: int


# ── 거래처 ─────────────────────────────────────────────

class CustomerCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(default="corp", pattern="^(corp|individual)$")
    relation: str | None = Field(default=None, pattern="^(customer|supplier|both)$")
    biz_no: str | None = Field(default=None, max_length=20)
    ceo: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=500)
    memo: str | None = Field(default=None, max_length=2000)


class CustomerUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=200)
    type: str | None = Field(default=None, pattern="^(corp|individual)$")
    relation: str | None = Field(default=None, pattern="^(customer|supplier|both)$")
    biz_no: str | None = Field(default=None, max_length=20)
    ceo: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=500)
    memo: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None


class CustomerResponse(BaseModel):
    id: int
    name: str
    type: str
    relation: str | None = None
    biz_no: str | None
    ceo: str | None
    email: str | None
    phone: str | None
    address: str | None
    memo: str | None
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


# ── 상품 ───────────────────────────────────────────────

class ProductCreate(BaseModel):
    sku: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    unit: str | None = Field(default=None, max_length=20)
    price: Decimal = Field(default=0, ge=0)
    cost: Decimal | None = Field(default=None, ge=0)
    safety_stock: int = Field(default=0, ge=0)
    description: str | None = Field(default=None, max_length=2000)
    track_inventory: bool = True


class ProductUpdate(BaseModel):
    sku: str | None = Field(default=None, min_length=1, max_length=50)
    name: str | None = Field(default=None, min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    unit: str | None = Field(default=None, max_length=20)
    price: Decimal | None = Field(default=None, ge=0)
    cost: Decimal | None = Field(default=None, ge=0)
    safety_stock: int | None = Field(default=None, ge=0)
    description: str | None = Field(default=None, max_length=2000)
    is_active: bool | None = None
    track_inventory: bool | None = None


class ProductResponse(BaseModel):
    id: int
    sku: str
    name: str
    category: str | None
    unit: str | None
    price: Decimal
    cost: Decimal | None
    safety_stock: int
    description: str | None = None
    is_active: bool = True
    track_inventory: bool = True
    created_at: datetime

    model_config = {"from_attributes": True}


# ── 재고 조회 ──────────────────────────────────────────

class InventoryResponse(BaseModel):
    product_id: int
    sku: str
    product_name: str
    location: str
    quantity: Decimal
    safety_stock: int

    model_config = {"from_attributes": True}


# ── 경비 분류/경비 ─────────────────────────────────────

class ExpenseCategoryCreate(BaseModel):
    name: str = Field(min_length=1, max_length=100)


class ExpenseCategoryResponse(BaseModel):
    id: int
    name: str
    is_system: bool

    model_config = {"from_attributes": True}


class ExpenseCreate(BaseModel):
    category_id: int
    customer_id: int | None = None
    expense_date: date
    amount: Decimal = Field(gt=0)
    payee: str | None = Field(default=None, max_length=200)
    payment_method: str | None = Field(default=None, max_length=30)
    memo: str | None = Field(default=None, max_length=2000)


class ExpenseUpdate(BaseModel):
    category_id: int | None = None
    customer_id: int | None = None
    expense_date: date | None = None
    amount: Decimal | None = Field(default=None, gt=0)
    payee: str | None = Field(default=None, max_length=200)
    payment_method: str | None = Field(default=None, max_length=30)
    memo: str | None = Field(default=None, max_length=2000)


class ExpenseResponse(BaseModel):
    id: int
    category_id: int
    category_name: str | None = None
    customer_id: int | None = None
    customer_name: str | None = None
    expense_date: date
    amount: Decimal
    currency: str
    payee: str | None
    payment_method: str | None
    memo: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


# ── 매출 ───────────────────────────────────────────────

class SaleItemIn(BaseModel):
    """매출 품목 — product_id 지정 시 상품 정보로 설명·단가 보완 가능."""

    product_id: int | None = None
    description: str | None = Field(default=None, max_length=500)
    qty: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)


class SaleItemResponse(BaseModel):
    id: int
    product_id: int | None
    description: str | None
    qty: Decimal
    unit_price: Decimal
    amount: Decimal

    model_config = {"from_attributes": True}


class SaleCreate(BaseModel):
    customer_id: int
    doc_no: str | None = Field(default=None, max_length=50)  # 미지정 시 자동 채번
    issue_date: date | None = None
    due_date: date | None = None
    memo: str | None = Field(default=None, max_length=2000)
    items: list[SaleItemIn] = Field(min_length=1)


class SaleUpdate(BaseModel):
    """견적(quote) 상태에서만 수정 가능."""

    customer_id: int | None = None
    doc_no: str | None = Field(default=None, min_length=1, max_length=50)
    issue_date: date | None = None
    due_date: date | None = None
    memo: str | None = Field(default=None, max_length=2000)
    items: list[SaleItemIn] | None = Field(default=None, min_length=1)


class SaleResponse(BaseModel):
    id: int
    customer_id: int
    customer_name: str | None = None
    doc_no: str
    issue_date: date | None
    due_date: date | None
    status: str
    supply_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    paid_amount: Decimal
    receivable_amount: Decimal
    shipped_at: datetime | None
    memo: str | None
    items: list[SaleItemResponse] = []
    created_at: datetime

    model_config = {"from_attributes": True}


class PaymentCreate(BaseModel):
    paid_date: date
    amount: Decimal = Field(gt=0)
    method: str | None = Field(default=None, max_length=30)
    memo: str | None = Field(default=None, max_length=1000)


class PaymentResponse(BaseModel):
    id: int
    sale_id: int
    paid_date: date
    amount: Decimal
    method: str | None
    memo: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ReceivableItem(BaseModel):
    sale_id: int
    doc_no: str
    customer_id: int
    customer_name: str | None = None
    total_amount: Decimal
    paid_amount: Decimal
    receivable_amount: Decimal
    due_date: date | None


class ReceivableSummary(BaseModel):
    customer_id: int
    customer_name: str | None = None
    sale_count: int
    total_receivable: Decimal


class SaleHistoryItem(BaseModel):
    action: str
    summary: dict | None
    user_id: int | None
    created_at: datetime


# ── 재고 이동/조정 ─────────────────────────────────────

class MovementResponse(BaseModel):
    id: int
    product_id: int
    sku: str | None = None
    product_name: str | None = None
    movement_type: str
    qty: Decimal
    ref_type: str | None
    ref_id: int | None
    moved_at: datetime
    by_user_id: int | None

    model_config = {"from_attributes": True}


class AdjustmentCreate(BaseModel):
    product_id: int
    location: str = Field(default="기본", max_length=100)
    qty: Decimal  # 양수=증가, 음수=감소
    reason: str = Field(min_length=1, max_length=500)


# ── 매입/발주 ──────────────────────────────────────────

class PurchaseItemIn(BaseModel):
    """발주 품목 — product_id 지정 시 상품명으로 설명 보완."""

    product_id: int | None = None
    description: str | None = Field(default=None, max_length=500)
    qty: Decimal = Field(gt=0)
    unit_price: Decimal = Field(ge=0)


class PurchaseItemResponse(BaseModel):
    id: int
    product_id: int | None
    description: str | None
    qty: Decimal
    unit_price: Decimal
    amount: Decimal
    received_qty: Decimal
    remaining_qty: Decimal = Decimal("0")  # qty - received_qty (응답 시 계산)

    model_config = {"from_attributes": True}


class PurchaseCreate(BaseModel):
    customer_id: int  # 공급처
    doc_no: str | None = Field(default=None, max_length=50)  # 미지정 시 자동 채번
    order_date: date | None = None
    expected_date: date | None = None  # 입고 예정일
    memo: str | None = Field(default=None, max_length=2000)
    items: list[PurchaseItemIn] = Field(min_length=1)


class PurchaseUpdate(BaseModel):
    """draft 상태에서만 수정 가능."""

    customer_id: int | None = None
    doc_no: str | None = Field(default=None, min_length=1, max_length=50)
    order_date: date | None = None
    expected_date: date | None = None
    memo: str | None = Field(default=None, max_length=2000)
    items: list[PurchaseItemIn] | None = Field(default=None, min_length=1)


class PurchaseResponse(BaseModel):
    id: int
    customer_id: int
    supplier_name: str | None = None
    doc_no: str
    order_date: date | None
    expected_date: date | None
    status: str
    supply_amount: Decimal
    tax_amount: Decimal
    total_amount: Decimal
    memo: str | None
    items: list[PurchaseItemResponse] = []
    created_at: datetime

    model_config = {"from_attributes": True}


class ReceiptItemIn(BaseModel):
    """입고 품목 — purchase_item_id로 지정(해당 발주 소속 품목만 허용)."""

    purchase_item_id: int
    qty: Decimal = Field(gt=0)


class ReceiptCreate(BaseModel):
    received_date: date
    items: list[ReceiptItemIn] = Field(min_length=1)
    memo: str | None = Field(default=None, max_length=1000)


class ReceiptResponse(BaseModel):
    id: int
    purchase_id: int
    received_date: date
    items: list[dict]  # [{purchase_item_id, qty}]
    memo: str | None
    created_at: datetime

    model_config = {"from_attributes": True}
