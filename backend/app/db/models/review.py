"""review_jobs — 문서 검토·수정·승인·등록(4단계-5).

원칙:
- 원본 ai_analyses/mapping_jobs는 덮어쓰지 않는다 — 사용자 수정은 이 테이블에만 저장
- 승인(approved)과 등록(registered)은 분리된 상태이며, validated는 승인이 아니다
- 등록 완료 후 승인 취소만으로 업무 데이터가 삭제되지 않는다
"""
from sqlalchemy import ForeignKey, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin

# 상태 전이:
# pending(검토 대기) → validated(검증 통과) ⇄ needs_edit(수정 필요)
# validated → approved(승인) → registering(등록 중) → registered(등록 완료) | register_failed(등록 실패)
# pending/validated/needs_edit → rejected(반려) | cancelled(취소)
REVIEW_STATUSES = (
    "pending", "validated", "needs_edit", "approved", "rejected",
    "registering", "registered", "register_failed", "cancelled",
)


class ReviewJob(Base, TimestampMixin):
    __tablename__ = "review_jobs"
    __table_args__ = (
        # 매핑 작업당 검토는 하나 — 동일 문서의 중복 검토·승인 경합을 DB 제약으로 방지
        UniqueConstraint("mapping_job_id", name="uq_review_jobs_mapping"),
        Index("ix_review_jobs_ws", "workspace_id", "created_at"),
        Index("ix_review_jobs_status", "workspace_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), nullable=False, index=True)
    uploaded_file_id: Mapped[int] = mapped_column(ForeignKey("uploaded_files.id"), nullable=False)
    ai_analysis_id: Mapped[int] = mapped_column(ForeignKey("ai_analyses.id"), nullable=False)
    mapping_job_id: Mapped[int] = mapped_column(ForeignKey("mapping_jobs.id"), nullable=False)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    doc_type_code: Mapped[str] = mapped_column(String(30), nullable=False)
    target_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    direction: Mapped[str | None] = mapped_column(String(10), nullable=True)

    # 사용자 수정 최종 데이터 — {필드: 값}. 원본 매핑 값은 mapping_jobs에 보존
    edited_data: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    # 수정 이력 — [{field, before, after, user_id, at, reason}]
    edit_history: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    # 낙관적 잠금 버전 — 수정·승인·등록 시 일치해야 함. 오래된 화면의 승인 차단
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    validation: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # 최신 재검증 결과
    warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    reviewer_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approver_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    approved_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    approved_version: Mapped[int | None] = mapped_column(Integer, nullable=True)  # 승인 시점 버전
    approved_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)  # 승인 데이터 해시
    reject_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)

    # 등록 결과 — 실제 업무 레코드 연결(업무 테이블에 AI 전용 컬럼 추가하지 않음)
    registered_record_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    registered_record_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    registered_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    registered_payload: Mapped[dict | None] = mapped_column(JSON, nullable=True)  # 실제 등록 데이터
    idempotency_key: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    register_error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    register_error_detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    register_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
