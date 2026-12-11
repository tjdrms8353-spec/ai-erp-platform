"""AI 문서 분석 API 스키마 — 내부 분석 키·프롬프트·API 키는 응답에 포함하지 않는다."""
from datetime import datetime
from typing import Any

from pydantic import BaseModel


class AnalysisJobResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    uploaded_file_id: int
    ocr_job_id: int
    status: str
    provider: str
    model: str
    model_version: str
    prompt_version: str
    schema_version: str
    is_real_llm: bool
    doc_type: str | None
    doc_type_candidates: list[str]
    needs_review: bool
    review_reason: str | None
    warnings: list[str]
    error_code: str | None
    error_detail: str | None
    retry_count: int
    elapsed_ms: int | None
    created_at: datetime | None
    finished_at: str | None
    reused: bool = False


class AnalysisResultResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    status: str
    doc_type: str | None
    doc_type_candidates: list[str]
    extracted: dict[str, Any]
    evidence: dict[str, Any]
    warnings: list[str]
    needs_review: bool
    review_reason: str | None
    input_tokens: int | None
    output_tokens: int | None
    cost_krw: float | None
    cost_estimated: bool
    is_real_llm: bool


class ProviderStatusResponse(BaseModel):
    provider: str
    model: str
    model_version: str
    available: bool
    unavailable_reason: str | None
    is_real_llm: bool
    external_enabled: bool
    monthly_budget_krw: int
    max_input_tokens: int
    max_output_tokens: int
    prompt_version: str
    schema_version: str
