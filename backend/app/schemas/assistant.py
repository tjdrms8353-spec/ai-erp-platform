"""AI 업무 비서 스키마 — 대화/메시지/읽기 전용 도구."""
from datetime import date, datetime
from typing import Any, Generic, TypeVar

from pydantic import BaseModel, Field, model_validator

T = TypeVar("T")
MAX_MESSAGE_CHARS = 4000
MAX_QUERY_DAYS = 370
MAX_LIMIT = 100


class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    size: int


class ConversationCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)


class ConversationUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    status: str | None = Field(default=None, pattern="^(active|archived)$")


class ConversationResponse(BaseModel):
    id: int
    workspace_id: int
    user_id: int
    title: str
    status: str
    last_message_at: datetime | None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class MessageCreate(BaseModel):
    content: str = Field(min_length=1, max_length=MAX_MESSAGE_CHARS)


class MessageResponse(BaseModel):
    id: int
    conversation_id: int
    workspace_id: int
    role: str
    content: str
    status: str
    meta_json: dict | None = None
    provider: str | None
    model: str | None
    prompt_version: str | None
    input_tokens: int | None
    output_tokens: int | None
    processing_ms: int | None
    error_code: str | None
    created_at: datetime

    model_config = {"from_attributes": True}


class ToolInputBase(BaseModel):
    from_date: date | None = None
    to_date: date | None = None
    limit: int = Field(default=20, ge=1, le=MAX_LIMIT)
    offset: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_range(self):
        if self.from_date and self.to_date:
            if self.from_date > self.to_date:
                raise ValueError("시작일은 종료일보다 늦을 수 없습니다")
            if (self.to_date - self.from_date).days > MAX_QUERY_DAYS:
                raise ValueError(f"최대 조회 기간은 {MAX_QUERY_DAYS}일입니다")
        return self


class SearchToolInput(ToolInputBase):
    query: str | None = Field(default=None, max_length=100)
    status: str | None = Field(default=None, max_length=30)


class IdToolInput(ToolInputBase):
    id: int | None = Field(default=None, ge=1)


class CustomerToolInput(ToolInputBase):
    query: str | None = Field(default=None, max_length=100)
    relation: str | None = Field(default=None, pattern="^(customer|supplier|both)$")
    customer_id: int | None = Field(default=None, ge=1)


class AccountToolInput(ToolInputBase):
    account_id: int | None = Field(default=None, ge=1)


class ProductToolInput(ToolInputBase):
    query: str | None = Field(default=None, max_length=100)
    product_id: int | None = Field(default=None, ge=1)
    low_stock_threshold: int | None = Field(default=None, ge=0, le=1000000)
    track_inventory: bool | None = None


class DocumentToolInput(ToolInputBase):
    query: str | None = Field(default=None, max_length=100)
    doc_category: str | None = Field(default=None, max_length=50)
    tag: str | None = Field(default=None, max_length=50)


class ScheduleTodoInput(ToolInputBase):
    include_completed: bool = False


class ToolSpecResponse(BaseModel):
    code: str
    name: str
    description: str
    domain: str
    workspace_types: list[str]
    module_code: str
    min_role: str
    input_schema: dict[str, Any]
    output_schema: dict[str, Any]
    max_rows: int
    timeout_seconds: int


class ToolExecuteRequest(BaseModel):
    tool_code: str = Field(min_length=1, max_length=80)
    input: dict[str, Any] = Field(default_factory=dict)
    conversation_id: int | None = Field(default=None, ge=1)
    message_id: int | None = Field(default=None, ge=1)


class ToolResultEnvelope(BaseModel):
    tool_code: str
    domain: str
    period: dict[str, str | None]
    queried_at: datetime
    filters: dict[str, Any]
    currency: str
    data: dict[str, Any]
    aggregation_basis: str
    total_count: int
    returned_count: int
    limited: bool
    empty: bool
    source_links: list[dict[str, str]] = Field(default_factory=list)


class ToolRunResponse(BaseModel):
    id: int
    conversation_id: int | None
    message_id: int | None
    workspace_id: int
    user_id: int
    tool_code: str
    input_json: dict[str, Any]
    result_json: dict[str, Any] | None
    status: str
    duration_ms: int | None
    error_code: str | None
    executed_at: datetime

    model_config = {"from_attributes": True}


class ToolExecuteResponse(BaseModel):
    run: ToolRunResponse
    result: ToolResultEnvelope


class AssistantProviderStatus(BaseModel):
    provider: str
    model: str
    available: bool
    unavailable_reason: str | None
    prompt_version: str
    external_enabled: bool
    monthly_budget_krw: int
    max_input_tokens: int
    max_output_tokens: int
    max_concurrent_jobs: int
    active_inferences: int
    waiting_inferences: int
    max_context_messages: int
    max_message_chars: int


# ── 5단계-4 업무 실행 제안·승인 ──

class WriteToolSpecResponse(BaseModel):
    code: str
    name: str
    description: str
    required_fields: list[str]
    editable_fields: list[str]
    risk_level: str
    module: str


class ProposalCreateRequest(BaseModel):
    model_config = {"extra": "forbid"}
    action_type: str = Field(max_length=80)
    extracted: dict
    conversation_id: int | None = None
    message_id: int | None = None
    idempotency_key: str | None = Field(default=None, max_length=128)


class ProposalResponse(BaseModel):
    id: int
    workspace_id: int
    conversation_id: int | None
    message_id: int | None
    requester_id: int
    approver_id: int | None
    action_type: str
    payload_json: dict
    ai_extracted_json: dict | None
    user_edited_json: dict | None
    validation_json: dict | None
    preview_json: dict | None
    risk_level: str | None
    status: str
    version: int
    approval_hash: str | None
    approved_at: datetime | None
    rejected_at: datetime | None
    reject_reason: str | None
    cancelled_at: datetime | None
    expires_at: datetime | None
    last_editor_id: int | None
    last_edit_reason: str | None
    idempotency_key: str
    result_record_type: str | None = None
    result_record_id: int | None = None
    error_code: str | None = None
    error_detail: str | None = None
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class ProposalEditRequest(BaseModel):
    model_config = {"extra": "forbid"}
    edits: dict
    expected_version: int = Field(ge=1)
    edit_reason: str | None = Field(default=None, max_length=300)


class ProposalApproveRequest(BaseModel):
    model_config = {"extra": "forbid"}
    expected_version: int = Field(ge=1)


class ProposalRejectRequest(BaseModel):
    model_config = {"extra": "forbid"}
    reason: str | None = Field(default=None, max_length=500)


# ── 5단계-5 실제 업무 실행 ──

class ProposalExecuteRequest(BaseModel):
    """실행 요청 — 업무 데이터는 받지 않고 승인 버전과 명시적 확인만 검증한다."""

    model_config = {"extra": "forbid"}
    expected_version: int = Field(ge=1)
    confirm: bool = False


class ExecutionResponse(BaseModel):
    id: int
    pending_action_id: int
    workspace_id: int
    conversation_id: int | None
    message_id: int | None
    executor_id: int
    action_type: str
    approved_version: int
    approval_hash: str
    status: str
    idempotency_key: str
    started_at: datetime
    completed_at: datetime | None
    result_record_type: str | None
    result_record_id: int | None
    result_json: dict | None
    link_path: str | None
    error_code: str | None
    error_detail: str | None
    retry_count: int
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}
