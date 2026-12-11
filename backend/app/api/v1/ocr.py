"""OCR API — /ocr 네임스페이스(files/documents와 분리 — AI 문서 API 충돌 방지).

업로드와 OCR 실행은 명확히 분리: 사용자가 명시적으로 요청해야만 처리한다.
모든 처리는 로컬 — 외부 서비스로 문서·결과를 전송하지 않는다.
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.core.exceptions import AppError
from app.db.models.core import MemberRole, Membership
from app.db.models.ocr import OcrJob
from app.db.session import get_db
from app.schemas.b2b import Page
from app.services.ocr import jobs as svc

router = APIRouter(prefix="/ocr", tags=["ocr"])

CanRead = require_module("files")  # 파일 모듈과 동일 권한 체계 재사용
CanWrite = require_module("files", MemberRole.MEMBER)


def _job_dict(job: OcrJob, include_text: bool = False) -> dict:
    body = {
        "id": job.id,
        "uploaded_file_id": job.uploaded_file_id,
        "status": job.status,
        "engine": job.engine,
        "engine_version": job.engine_version,
        "languages": job.languages,
        "total_pages": job.total_pages,
        "processed_pages": job.processed_pages,
        "confidence": job.confidence,
        "warnings": job.warnings or [],
        "error_code": job.error_code,
        "error_detail": job.error_detail,
        "retry_count": job.retry_count,
        "elapsed_ms": job.elapsed_ms,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "finished_at": job.finished_at,
    }
    if include_text:
        body["full_text"] = job.full_text
        body["pages"] = job.pages or []
    return body


def _get_job(db: Session, workspace_id: int, job_id: int) -> OcrJob:
    job = db.scalar(select(OcrJob).where(
        OcrJob.id == job_id, OcrJob.workspace_id == workspace_id, OcrJob.deleted_at.is_(None)))
    if job is None:
        raise AppError(detail="OCR 작업을 찾을 수 없습니다", code="OCR_JOB_NOT_FOUND", status_code=404)
    return job


@router.post("/files/{file_id}", status_code=202)
def request_ocr(
    file_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
    languages: str | None = Query(None, pattern=r"^(kor\+eng|kor|eng)$"),
):
    """등록된 파일의 OCR 처리 요청 — 비동기(202). 동일 설정 완료 결과가 있으면 재사용 표시."""
    job, reused = svc.request_ocr(db, membership.workspace_id, current_user.id, file_id, languages)
    body = _job_dict(job)
    body["reused"] = reused
    return body


@router.get("/jobs")
def list_jobs(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status: str | None = None,
):
    conds = [OcrJob.workspace_id == membership.workspace_id, OcrJob.deleted_at.is_(None)]
    if status:
        conds.append(OcrJob.status == status)
    total = db.scalar(select(func.count(OcrJob.id)).where(*conds)) or 0
    items = list(db.scalars(select(OcrJob).where(*conds)
                            .order_by(OcrJob.created_at.desc())
                            .offset((page - 1) * size).limit(size)).all())
    return Page(items=[_job_dict(j) for j in items], total=total, page=page, size=size)


@router.get("/jobs/{job_id}")
def get_job(
    job_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    include_text: bool = Query(True),
):
    """작업 상태+결과 조회 — include_text로 전체 텍스트·페이지별 결과 포함."""
    return _job_dict(_get_job(db, membership.workspace_id, job_id), include_text=include_text)


@router.get("/jobs/{job_id}/pages")
def get_job_pages(
    job_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """페이지별 결과 — 처리 방식(ocr/pdf_text)·문자 수·신뢰도·경고 포함."""
    job = _get_job(db, membership.workspace_id, job_id)
    return {"job_id": job.id, "total_pages": job.total_pages, "pages": job.pages or []}


@router.post("/jobs/{job_id}/retry", status_code=202)
def retry(
    job_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """실패 작업 재시도 — 완료 작업의 재처리는 파일 단위 재요청(설정 변경 시)."""
    job = svc.retry_job(db, membership.workspace_id, current_user.id, job_id)
    return _job_dict(job)
