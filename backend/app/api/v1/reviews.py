"""검토·승인·등록 API(4단계-5) — /reviews.

권한 설계:
- 검토 생성·조회·수정: files 모듈 MEMBER 이상(viewer 수정 차단)
- 승인·등록: 대상 업무 모듈(expenses/purchases/sales/transactions/documents)의 쓰기 권한과 연결
  — viewer·비활성 모듈·타 워크스페이스 차단
"""
from fastapi import APIRouter, Depends, Header, Query
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.core.exceptions import AppError, ForbiddenError
from app.core.modules import modules_for_type
from app.core.rbac import role_at_least
from app.db.models.analysis import AiAnalysis
from app.db.models.core import MemberRole, ModuleSetting
from app.db.models.files import UploadedFile
from app.db.models.mapping import MappingJob
from app.db.models.review import ReviewJob
from app.db.session import get_db
from app.services.review import service as svc
from app.services.review.adapters import register as do_register

router = APIRouter(prefix="/reviews", tags=["reviews"])

CanRead = require_module("files")
CanWrite = require_module("files", MemberRole.MEMBER)

# 대상 업무 코드 → 실제 업무 모듈 — 승인·등록 권한 연결(서버 고정)
TARGET_MODULE = {
    "b2b_expense": "expenses",
    "b2b_purchase_draft": "purchases",
    "b2b_sale_quote_draft": "sales",
    "b2b_purchase_receipt_candidate": "purchases",
    "b2c_transaction": "transactions",
    "b2c_document": "documents",
}


def _check_target_write(membership, db: Session, job: ReviewJob) -> None:
    """승인·등록 시 대상 업무의 쓰기 권한 + 모듈 활성 상태를 최신 기준으로 검증.

    승인 후 모듈이 비활성화되거나 권한이 제거되면 등록이 차단된다.
    """
    if not role_at_least(membership.role, MemberRole.MEMBER):
        raise ForbiddenError()
    module = TARGET_MODULE.get(job.target_code or "")
    if module is None:
        raise AppError(detail="지원하지 않는 업무 대상입니다", code="TARGET_UNSUPPORTED", status_code=422)
    ws = membership.workspace
    if module not in modules_for_type(ws.type):
        raise AppError(detail="이 워크스페이스 유형에서 사용할 수 없는 모듈입니다",
                       code="MODULE_DISABLED", status_code=403)
    setting = db.scalar(select(ModuleSetting).where(
        ModuleSetting.workspace_id == ws.id, ModuleSetting.module_code == module))
    if setting is not None and not setting.enabled:
        raise AppError(detail="대상 업무 모듈이 비활성화되어 승인·등록할 수 없습니다",
                       code="MODULE_DISABLED", status_code=403)


def _dump(job: ReviewJob) -> dict:
    return {
        "id": job.id, "workspace_id": job.workspace_id, "status": job.status,
        "doc_type_code": job.doc_type_code, "target_code": job.target_code, "direction": job.direction,
        "uploaded_file_id": job.uploaded_file_id, "ai_analysis_id": job.ai_analysis_id,
        "mapping_job_id": job.mapping_job_id, "version": job.version,
        "edited_data": job.edited_data, "validation": job.validation, "warnings": job.warnings,
        "edit_history": job.edit_history, "approved_version": job.approved_version,
        "approver_id": job.approver_id, "approved_at": job.approved_at,
        "reject_reason": job.reject_reason,
        "registered_record_type": job.registered_record_type,
        "registered_record_id": job.registered_record_id, "registered_at": job.registered_at,
        "registered_payload": job.registered_payload,
        "register_error_code": job.register_error_code, "register_error_detail": job.register_error_detail,
        "register_attempts": job.register_attempts,
        "created_at": job.created_at.isoformat() if job.created_at else None,
        "updated_at": job.updated_at.isoformat() if job.updated_at else None,
    }


class ReviewRequestIn(BaseModel):
    mapping_id: int


class ReviewEditIn(BaseModel):
    edits: dict = Field(min_length=1)
    version: int
    reason: str | None = Field(default=None, max_length=500)


class VersionIn(BaseModel):
    version: int


class RejectIn(BaseModel):
    reason: str = Field(min_length=1, max_length=500)


@router.post("", status_code=201)
def request_review(body: ReviewRequestIn, current_user: CurrentUser,
                   membership = Depends(CanWrite), db: Session = Depends(get_db)):
    job, reused = svc.request_review(db, membership.workspace_id, current_user.id, body.mapping_id)
    return {**_dump(job), "reused": reused}


@router.get("")
def list_reviews(current_user: CurrentUser, membership = Depends(CanRead),
                 db: Session = Depends(get_db),
                 status: str | None = Query(default=None),
                 page: int = Query(default=1, ge=1), size: int = Query(default=20, ge=1, le=100)):
    ws = membership.workspace_id
    stmt = select(ReviewJob).where(ReviewJob.workspace_id == ws, ReviewJob.deleted_at.is_(None))
    if status:
        stmt = stmt.where(ReviewJob.status == status)
    total = len(db.scalars(stmt).all())
    items = db.scalars(stmt.order_by(ReviewJob.id.desc()).offset((page - 1) * size).limit(size)).all()
    return {"items": [_dump(j) for j in items], "total": total, "page": page, "size": size}


@router.get("/{review_id}")
def get_review(review_id: int, current_user: CurrentUser,
               membership = Depends(CanRead), db: Session = Depends(get_db)):
    """검토 상세 — 원본 문서·AI 추출값·매핑 후보·등록 영향 미리보기 포함."""
    ws = membership.workspace_id
    job = svc.get_review(db, ws, review_id)
    mapping = db.get(MappingJob, job.mapping_job_id)
    analysis = db.get(AiAnalysis, job.ai_analysis_id)
    file = db.get(UploadedFile, job.uploaded_file_id)
    return {
        **_dump(job),
        "source": {
            "file_name": file.original_name if file else None, "file_id": job.uploaded_file_id,
            "ocr_job_id": analysis.ocr_job_id if analysis else None,
            "extracted_fields": analysis.extracted if analysis else {},
            "mapping_result": mapping.mapped_data if mapping else {},
            "original_mapping_errors": mapping.errors if mapping else [],
        },
        "impact_preview": svc.impact_preview(db, ws, job),
    }


@router.get("/{review_id}/preview")
def preview(review_id: int, current_user: CurrentUser,
            membership = Depends(CanRead), db: Session = Depends(get_db)):
    job = svc.get_review(db, membership.workspace_id, review_id)
    return svc.impact_preview(db, membership.workspace_id, job)


@router.patch("/{review_id}")
def edit(review_id: int, body: ReviewEditIn, current_user: CurrentUser,
         membership = Depends(CanWrite), db: Session = Depends(get_db)):
    return _dump(svc.edit_review(db, membership.workspace_id, current_user.id,
                                 review_id, body.edits, body.version, body.reason))


@router.post("/{review_id}/revalidate")
def revalidate(review_id: int, current_user: CurrentUser,
               membership = Depends(CanWrite), db: Session = Depends(get_db)):
    return _dump(svc.run_revalidation(db, membership.workspace_id, current_user.id, review_id))


@router.post("/{review_id}/approve")
def approve(review_id: int, body: VersionIn, current_user: CurrentUser,
            membership = Depends(CanWrite), db: Session = Depends(get_db)):
    ws = membership.workspace_id
    job = svc.get_review(db, ws, review_id)
    _check_target_write(membership, db, job)  # 대상 업무 쓰기 권한 + 모듈 활성 최신 검증
    return _dump(svc.approve(db, ws, current_user.id, review_id, body.version))


@router.post("/{review_id}/reject")
def reject(review_id: int, body: RejectIn, current_user: CurrentUser,
           membership = Depends(CanWrite), db: Session = Depends(get_db)):
    ws = membership.workspace_id
    job = svc.get_review(db, ws, review_id)
    _check_target_write(membership, db, job)
    return _dump(svc.reject(db, ws, current_user.id, review_id, body.reason))


@router.post("/{review_id}/reopen")
def reopen(review_id: int, current_user: CurrentUser,
           membership = Depends(CanWrite), db: Session = Depends(get_db)):
    return _dump(svc.reopen(db, membership.workspace_id, current_user.id, review_id))


@router.post("/{review_id}/register")
def register_review(review_id: int, body: VersionIn, current_user: CurrentUser,
                    membership = Depends(CanWrite), db: Session = Depends(get_db),
                    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key")):
    """승인된 검토를 실제 업무 데이터로 등록 — 승인과 분리된 명시적 단계."""
    ws = membership.workspace_id
    job = svc.get_review(db, ws, review_id)
    _check_target_write(membership, db, job)  # 등록 시점에도 최신 권한·모듈 검증
    return _dump(do_register(db, ws, current_user.id, review_id, body.version, idempotency_key))


@router.get("/{review_id}/registration")
def registration_result(review_id: int, current_user: CurrentUser,
                        membership = Depends(CanRead), db: Session = Depends(get_db)):
    """등록 결과 및 원본 증빙 연결 — 향후 업무 상세 화면에서 승인 이력 조회용."""
    job = svc.get_review(db, membership.workspace_id, review_id)
    return {
        "review_id": job.id, "status": job.status, "target_code": job.target_code,
        "registered_record_type": job.registered_record_type,
        "registered_record_id": job.registered_record_id,
        "registered_at": job.registered_at, "registered_payload": job.registered_payload,
        "register_error_code": job.register_error_code, "register_error_detail": job.register_error_detail,
        "evidence": {
            "file_id": job.uploaded_file_id, "ai_analysis_id": job.ai_analysis_id,
            "mapping_job_id": job.mapping_job_id, "approved_version": job.approved_version,
        },
    }
