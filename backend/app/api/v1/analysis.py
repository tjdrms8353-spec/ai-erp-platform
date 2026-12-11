"""AI 문서 분석 API — /analysis 네임스페이스.

OCR 결과를 입력으로 비동기 분석을 요청한다. 분석 결과는 사용자 검토 전까지
실제 업무 데이터가 아니며 ERP/개인 업무 테이블에 자동 등록하지 않는다.
"""
from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.core.exceptions import AppError
from app.db.models.analysis import AiAnalysis
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.analysis import AnalysisJobResponse, AnalysisResultResponse, ProviderStatusResponse
from app.schemas.b2b import Page
from app.services import analysis as svc

router = APIRouter(prefix="/analysis", tags=["analysis"])

CanRead = require_module("files")  # 파일·OCR과 동일 권한 체계 재사용
CanWrite = require_module("files", MemberRole.MEMBER)  # viewer 실행 차단


def _get_analysis(db: Session, workspace_id: int, analysis_id: int) -> AiAnalysis:
    analysis = db.scalar(select(AiAnalysis).where(
        AiAnalysis.id == analysis_id,
        AiAnalysis.workspace_id == workspace_id,
        AiAnalysis.deleted_at.is_(None),
    ))
    if analysis is None:
        raise AppError(detail="AI 분석 작업을 찾을 수 없습니다", code="ANALYSIS_NOT_FOUND", status_code=404)
    return analysis


@router.post("/ocr-jobs/{ocr_job_id}", response_model=AnalysisJobResponse, status_code=202)
def request_analysis(
    ocr_job_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """OCR 결과에 대한 AI 분석 요청 — 비동기 202. 동일 설정 완료 결과는 재사용."""
    analysis, reused = svc.request_analysis(db, membership.workspace_id, current_user.id, ocr_job_id)
    body = AnalysisJobResponse.model_validate(analysis)
    body.reused = reused
    return body


@router.get("/jobs", response_model=Page[AnalysisJobResponse])
def list_jobs(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    status: str | None = Query(None, pattern="^(pending|processing|completed|review|failed)$"),
    doc_type: str | None = None,
):
    """분석 작업 목록 — 워크스페이스 내부 데이터만 조회."""
    conds = [AiAnalysis.workspace_id == membership.workspace_id, AiAnalysis.deleted_at.is_(None)]
    if status:
        conds.append(AiAnalysis.status == status)
    if doc_type:
        conds.append(AiAnalysis.doc_type == doc_type)
    total = db.scalar(select(func.count(AiAnalysis.id)).where(*conds)) or 0
    items = list(db.scalars(select(AiAnalysis).where(*conds)
                            .order_by(AiAnalysis.created_at.desc())
                            .offset((page - 1) * size).limit(size)).all())
    return Page(items=items, total=total, page=page, size=size)


@router.get("/jobs/{analysis_id}", response_model=AnalysisJobResponse)
def get_job(
    analysis_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """분석 작업 상태·메타데이터 조회 — 구조화 결과는 /result에서 조회."""
    return _get_analysis(db, membership.workspace_id, analysis_id)


@router.get("/jobs/{analysis_id}/result", response_model=AnalysisResultResponse)
def get_result(
    analysis_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    """구조화 결과·원문 근거·경고·토큰/비용 정보 조회."""
    return _get_analysis(db, membership.workspace_id, analysis_id)


@router.post("/jobs/{analysis_id}/retry", response_model=AnalysisJobResponse, status_code=202)
def retry(
    analysis_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """실패한 분석 재시도 — 원자적 상태 전이로 중복 재시도를 차단."""
    return svc.retry_analysis(db, membership.workspace_id, current_user.id, analysis_id)


@router.get("/provider/status", response_model=ProviderStatusResponse)
def get_provider_status(
    membership: Membership = Depends(CanRead),
):
    """현재 Provider 상태 — API 키·프롬프트 본문은 노출하지 않는다."""
    return svc.provider_status()
