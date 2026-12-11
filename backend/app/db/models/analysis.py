"""AI 문서 분석 모델 — OCR 결과를 입력으로 문서 유형 분류·구조화 데이터 저장.

사용자 승인 전 분석 결과는 실제 업무 데이터가 아니다(4단계-4/5에서 검토·승인 연결).
OCR 원문은 중복 저장하지 않고 ocr_job 참조만 유지한다.
"""
from sqlalchemy import BigInteger, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin

# 상태: pending(대기) processing(분석 중) completed(완료) review(검토 필요) failed(실패)
ANALYSIS_STATUSES = ("pending", "processing", "completed", "review", "failed")


class AiAnalysis(Base, TimestampMixin):
    __tablename__ = "ai_analyses"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), nullable=False, index=True)
    uploaded_file_id: Mapped[int] = mapped_column(ForeignKey("uploaded_files.id"), nullable=False)
    ocr_job_id: Mapped[int] = mapped_column(ForeignKey("ocr_jobs.id"), nullable=False)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    provider: Mapped[str] = mapped_column(String(30), nullable=False)  # rules/mock/향후 실제 LLM
    model: Mapped[str] = mapped_column(String(60), nullable=False, default="")
    model_version: Mapped[str] = mapped_column(String(40), nullable=False, default="")
    prompt_version: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    schema_version: Mapped[str] = mapped_column(String(20), nullable=False, default="")
    is_real_llm: Mapped[bool] = mapped_column(nullable=False, default=False)
    # 재사용 키: 파일+ocr_job+provider+model+prompt+schema — 동일 시 기존 결과 재사용
    analysis_key: Mapped[str] = mapped_column(String(200), nullable=False)

    doc_type: Mapped[str | None] = mapped_column(String(30), nullable=True)
    doc_type_candidates: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    extracted: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # 구조화 결과
    evidence: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)  # 원문 근거
    warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    needs_review: Mapped[bool] = mapped_column(nullable=False, default=True)
    review_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)

    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cost_krw: Mapped[float | None] = mapped_column(nullable=True)  # 실제 비용 — 추정과 구분
    cost_estimated: Mapped[bool] = mapped_column(nullable=False, default=False)

    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    elapsed_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    finished_at: Mapped[str | None] = mapped_column(String(40), nullable=True)

    __table_args__ = (
        Index("ix_ai_analyses_key", "uploaded_file_id", "analysis_key"),
        Index("ix_ai_analyses_ws", "workspace_id", "created_at"),
    )
