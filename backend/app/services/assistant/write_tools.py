"""업무 실행 제안용 쓰기 도구 registry — read-only 조회 registry와 완전 분리.

안전 원칙:
- 이 registry는 업무 실행 "제안" 데이터만 만든다. 실제 업무 서비스 실행 핸들러는 없으며
  5단계-5에서 별도 승인 실행 경로로 연결한다.
- 금액·수량 계산은 모두 서버가 수행한다(LLM 계산 불신).
- 모든 입력은 Pydantic 스키마로 검증하고, SQL/테이블/함수/URL 키는 금지한다.
- 고위험 업무(입출고·재고 조정·수금·삭제·잔액 직접 변경·송금·권한 변경·대량 작업)는 등록하지 않는다.
"""
from datetime import date, datetime
from decimal import Decimal, ROUND_HALF_UP

from pydantic import BaseModel, Field, field_validator

VAT_RATE = Decimal("0.10")  # 기존 매출/매입 서비스와 동일한 정책
FORBIDDEN_KEYS = {"sql", "table", "function", "url", "workspace_id", "user_id", "db"}

BUSINESS = ("COMPANY", "SOLE_PROPRIETOR")
PERSONAL = ("PERSONAL",)

# 실행 위험 수준 — 승인 UI 표시·정책 분기용
RISK_LOW = "low"        # 마스터 데이터·일정·할 일 등 가역적 단순 등록
RISK_MEDIUM = "medium"  # 금액이 발생하는 거래·경비 등록


def q2(v: Decimal) -> Decimal:
    return Decimal(v).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


# ── 입력 스키마(제안 데이터용 — 기존 Create 스키마와 호환되도록 동일 필드 구성) ──

class CustomerProposalInput(BaseModel):
    model_config = {"extra": "forbid"}
    name: str = Field(min_length=1, max_length=200)
    type: str = Field(default="corp", pattern="^(corp|individual)$")
    relation: str | None = Field(default=None, pattern="^(customer|supplier|both)$")
    biz_no: str | None = Field(default=None, max_length=20)
    ceo: str | None = Field(default=None, max_length=100)
    email: str | None = Field(default=None, max_length=320)
    phone: str | None = Field(default=None, max_length=50)
    address: str | None = Field(default=None, max_length=500)
    memo: str | None = Field(default=None, max_length=2000)


class ProductProposalInput(BaseModel):
    model_config = {"extra": "forbid"}
    sku: str = Field(min_length=1, max_length=50)
    name: str = Field(min_length=1, max_length=200)
    category: str | None = Field(default=None, max_length=100)
    unit: str | None = Field(default=None, max_length=20)
    price: Decimal = Field(default=0, ge=0)
    cost: Decimal = Field(default=0, ge=0)
    description: str | None = Field(default=None, max_length=2000)
    safety_stock: int = Field(default=0, ge=0)
    track_inventory: bool = True


class ExpenseProposalInput(BaseModel):
    model_config = {"extra": "forbid"}
    category_id: int | None = None
    category_name: str | None = Field(default=None, max_length=100)  # 자연어 매칭용 — 최종은 category_id로 해석
    customer_id: int | None = None
    customer_name: str | None = Field(default=None, max_length=200)  # 지출 연결 거래처 자연어 매칭용
    expense_date: date | None = None
    amount: Decimal | None = Field(default=None, gt=0, le=Decimal("99999999999"))
    payee: str | None = Field(default=None, max_length=200)
    payment_method: str | None = Field(default=None, max_length=30)
    memo: str | None = Field(default=None, max_length=2000)


class OrderItemInput(BaseModel):
    model_config = {"extra": "forbid"}
    product_id: int | None = None
    product_name: str | None = Field(default=None, max_length=200)  # 자연어 매칭용
    description: str | None = Field(default=None, max_length=500)
    qty: Decimal | None = Field(default=None, gt=0, le=Decimal("99999999"))
    unit_price: Decimal | None = Field(default=None, ge=0, le=Decimal("99999999999"))


class PurchaseProposalInput(BaseModel):
    model_config = {"extra": "forbid"}
    customer_id: int | None = None
    customer_name: str | None = Field(default=None, max_length=200)  # 공급처 자연어 매칭용
    order_date: date | None = None
    expected_date: date | None = None
    memo: str | None = Field(default=None, max_length=2000)
    items: list[OrderItemInput] = Field(default_factory=list, max_length=50)


class SaleProposalInput(BaseModel):
    model_config = {"extra": "forbid"}
    customer_id: int | None = None
    customer_name: str | None = Field(default=None, max_length=200)
    issue_date: date | None = None
    due_date: date | None = None
    memo: str | None = Field(default=None, max_length=2000)
    items: list[OrderItemInput] = Field(default_factory=list, max_length=50)


class TransactionProposalInput(BaseModel):
    model_config = {"extra": "forbid"}
    account_id: int | None = None
    account_name: str | None = Field(default=None, max_length=100)  # 자연어 매칭용
    category_id: int | None = None
    category_name: str | None = Field(default=None, max_length=100)
    txn_date: date | None = None
    amount: Decimal | None = Field(default=None, gt=0, le=Decimal("99999999999"))
    payment_method: str | None = Field(default=None, max_length=30)
    memo: str | None = Field(default=None, max_length=2000)


class ScheduleProposalInput(BaseModel):
    model_config = {"extra": "forbid"}
    title: str | None = Field(default=None, min_length=1, max_length=200)
    start_at: datetime | None = None
    end_at: datetime | None = None
    all_day: bool = False
    memo: str | None = Field(default=None, max_length=1000)

    @field_validator("end_at")
    @classmethod
    def end_after_start(cls, v, info):
        if v is not None and info.data.get("start_at") and v < info.data["start_at"]:
            raise ValueError("종료 시각은 시작 시각 이후여야 합니다")
        return v


class TodoProposalInput(BaseModel):
    model_config = {"extra": "forbid"}
    title: str | None = Field(default=None, min_length=1, max_length=200)
    due_date: date | None = None
    priority: str = Field(default="normal", pattern="^(low|normal|high)$")
    memo: str | None = Field(default=None, max_length=1000)  # 실행 시 기존 description 필드로 저장


# ── 도구 명세 ──

class WriteToolSpec:
    def __init__(self, code, name, description, ws_types, module, schema, required_fields,
                 editable_fields, risk_level, preview_kind):
        self.code = code
        self.name = name
        self.description = description
        self.ws_types = ws_types
        self.module = module
        self.schema = schema
        self.required_fields = required_fields      # 필수 입력(부족 시 추가 확인)
        self.editable_fields = editable_fields      # 사용자가 수정할 수 있는 필드
        self.risk_level = risk_level
        self.preview_kind = preview_kind            # 영향 미리보기 유형

    def public_dict(self) -> dict:
        return {
            "code": self.code, "name": self.name, "description": self.description,
            "required_fields": self.required_fields, "editable_fields": self.editable_fields,
            "risk_level": self.risk_level, "module": self.module,
        }


WRITE_TOOLS: dict[str, WriteToolSpec] = {}


def _reg(code, name, desc, ws_types, module, schema, required, editable, risk, preview_kind):
    WRITE_TOOLS[code] = WriteToolSpec(code, name, desc, ws_types, module, schema, required, editable, risk, preview_kind)


# B2B 5종
_reg("b2b_create_customer", "거래처 등록 제안", "신규 거래처(고객사/공급업체) 등록",
     BUSINESS, "customers", CustomerProposalInput,
     ["name"], ["name", "type", "relation", "biz_no", "ceo", "email", "phone", "address", "memo"], RISK_LOW, "master")
_reg("b2b_create_product", "상품 등록 제안", "신규 상품 마스터 등록",
     BUSINESS, "products", ProductProposalInput,
     ["sku", "name"], ["sku", "name", "category", "unit", "price", "cost", "description", "safety_stock", "track_inventory"], RISK_LOW, "master")
_reg("b2b_create_expense", "기업 경비 등록 제안", "기업 경비 지출 1건 등록",
     BUSINESS, "expenses", ExpenseProposalInput,
     ["expense_date", "amount"], ["category_id", "customer_id", "expense_date", "amount", "payee", "payment_method", "memo"], RISK_MEDIUM, "expense")
_reg("b2b_create_purchase_draft", "매입 발주 초안 제안", "draft 상태 발주서 생성(입고·재고 변동 없음)",
     BUSINESS, "purchases", PurchaseProposalInput,
     ["items"], ["customer_id", "order_date", "expected_date", "memo", "items"], RISK_MEDIUM, "purchase")
_reg("b2b_create_sale_quote", "매출 견적 초안 제안", "quote 상태 매출 견적 생성(출고·수금 발생 없음)",
     BUSINESS, "sales", SaleProposalInput,
     ["customer_id", "items"], ["customer_id", "issue_date", "due_date", "memo", "items"], RISK_MEDIUM, "sale")

# B2C 4종
_reg("b2c_create_income", "개인 수입 등록 제안", "개인 수입 거래 1건 등록",
     PERSONAL, "transactions", TransactionProposalInput,
     ["txn_date", "amount"], ["account_id", "category_id", "txn_date", "amount", "payment_method", "memo"], RISK_MEDIUM, "income")
_reg("b2c_create_expense", "개인 지출 등록 제안", "개인 지출 거래 1건 등록",
     PERSONAL, "transactions", TransactionProposalInput,
     ["txn_date", "amount"], ["account_id", "category_id", "txn_date", "amount", "payment_method", "memo"], RISK_MEDIUM, "expense")
_reg("b2c_create_schedule", "일정 등록 제안", "개인 일정 1건 등록",
     PERSONAL, "schedules", ScheduleProposalInput,
     ["title", "start_at"], ["title", "start_at", "end_at", "all_day", "memo"], RISK_LOW, "schedule")
_reg("b2c_create_todo", "할 일 등록 제안", "개인 할 일 1건 등록",
     PERSONAL, "todos", TodoProposalInput,
     ["title"], ["title", "due_date", "priority", "memo"], RISK_LOW, "todo")


def spec_for_ws(ws_type: str) -> list[WriteToolSpec]:
    return [s for s in WRITE_TOOLS.values() if ws_type in s.ws_types]


def amounts_for_items(items: list[dict]) -> dict:
    """발주/견적 품목의 공급가액·부가세·총액 — 기존 서비스와 동일한 서버 Decimal 계산."""
    supply = Decimal("0")
    lines = []
    for item in items:
        qty = Decimal(str(item["qty"]))
        unit = Decimal(str(item["unit_price"]))
        amount = q2(qty * unit)
        supply += amount
        lines.append({**item, "qty": float(qty), "unit_price": float(unit), "amount": float(amount)})
    tax = q2(supply * VAT_RATE)
    total = supply + tax
    return {
        "lines": lines,
        "supply_amount": float(supply),
        "tax_amount": float(tax),
        "total_amount": float(total),
    }
