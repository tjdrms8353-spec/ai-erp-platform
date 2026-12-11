"""문서 매핑 API — /mapping 네임스페이스(4단계-4).

매핑은 AI 분석 결과의 업무 입력 후보 생성·검증만 수행한다.
실제 업무 등록·사용자 승인 API는 4단계-5에서 구현 — 이 API는 업무 데이터를 변경하지 않는다.
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import Page
from app.schemas.mapping import (
    DocumentTypeResponse,
    MappingDetailResponse,
    MappingJobResponse,
    TargetResponse,
)
from app.services.mapping import service as svc

router = APIRouter(prefix="/mapping", tags=["mapping"])

CanRead = require_module("files")
CanWrite = require_module("files", MemberRole.MEMBER)  # viewer 매핑 실행 차단


@router.post("/analyses/{analysis_id}", response_model=MappingJobResponse, status_code=201)
def request_mapping(
    analysis_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
    force: bool = Query(False, description="True면 기존 매핑이 있어도 재매핑 이력 생성"),
):
    """AI 분석 결과 기반 매핑 요청 — 동기 처리. 동일 입력은 재사용."""
    job, reused = svc.request_mapping(db, membership.workspace_id, current_user.id, analysis_id, force=force)
    body = MappingJobResponse.model_validate(job)
    body.reused = reused
    return body


@router.get("/jobs", response_model=Page[MappingJobResponse])
def list_jobs(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None, pattern="^(pending|processing|completed|review|failed|validated)$"),
):
    items, total = svc.list_jobs(db, membership.workspace_id, page, size, status)
    return Page(items=items, total=total, page=page, size=size)


@router.get("/jobs/{job_id}", response_model=MappingDetailResponse)
def get_job(
    job_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """매핑 상세 — 후보 데이터·검증·중복 검사 결과 포함."""
    return svc.get_job(db, membership.workspace_id, job_id)


@router.get("/targets", response_model=list[TargetResponse])
def list_targets(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """지원 가능한 업무 대상 — 미구현 업무는 포함하지 않음."""
    return svc.supported_targets(db, membership.workspace_id, membership.workspace.type)


@router.get("/document-types", response_model=list[DocumentTypeResponse])
def list_document_types(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """문서 유형·매핑 설정 조회 — 시스템 기본 + 워크스페이스 커스텀."""
    svc.seed_document_types(db)  # 조회 시점에 기본 유형 보장(중복 시드 방지됨)
    from sqlalchemy import select

    from app.db.models.mapping import DocumentType
    rows = list(db.scalars(select(DocumentType).where(
        (DocumentType.workspace_id.is_(None)) | (DocumentType.workspace_id == membership.workspace_id),
        DocumentType.is_active.is_(True),
    ).order_by(DocumentType.code)).all())
    return rows


@router.get("/jobs/{job_id}/candidates/{kind}")
def get_candidates(
    job_id: int,
    kind: str,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """후보 조회 — customer/products/account/personal_category/expense_category/purchase."""
    job = svc.get_job(db, membership.workspace_id, job_id)
    allowed = ("customer", "products", "account", "personal_category", "expense_category", "purchase")
    if kind not in allowed:
        from app.core.exceptions import AppError
        raise AppError(detail="지원하지 않는 후보 유형입니다", code="CANDIDATE_KIND_UNKNOWN", status_code=404)
    return {"kind": kind, "data": (job.candidates or {}).get(kind)}
