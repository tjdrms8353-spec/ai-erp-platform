"""매핑 API 스키마 — 후보 데이터·검증 결과 계약(4단계-4)."""
from typing import Any

from pydantic import BaseModel


class MappingJobResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    uploaded_file_id: int
    ai_analysis_id: int
    status: str
    doc_type_code: str
    target_code: str | None
    direction: str | None
    doc_type_version: int
    warnings: list
    errors: list
    duplicates: dict
    remap_of_id: int | None
    reused: bool = False


class MappingDetailResponse(MappingJobResponse):
    mapped_data: dict
    candidates: dict
    validation: dict


class DocumentTypeResponse(BaseModel):
    model_config = {"from_attributes": True}

    id: int
    code: str
    name: str
    workspace_types: list
    target_candidates: list
    required_fields: list
    optional_fields: list
    is_system: bool
    is_active: bool
    version: int


class TargetResponse(BaseModel):
    code: str
    label: str
    doc_types: list
    module: str
    supported: bool
    unsupported_reason: str | None
    input_fields: dict[str, Any]


class ValidateCandidateRequest(BaseModel):
    """사용자 선택 반영 변경 후보 검증 — 원본 매핑 결과는 보존하고 변경분만 검증.

    허용 키는 target의 참조 필드뿐이며 임의 필드·테이블 지정은 불가.
    """
    overrides: dict[str, Any] = {}
