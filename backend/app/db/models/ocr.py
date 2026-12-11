"""OCR 작업 모델 — 파일 원본(uploaded_files)과 추출 결과를 분리 관리.

페이지별 결과는 JSON 컬럼으로 저장(최대 30페이지·텍스트 크기 제한 내에서는 별도 테이블 불필요).
향후 LLM 분석은 이 모델의 텍스트/페이지 정보를 재사용한다.
"""
from sqlalchemy import BigInteger, ForeignKey, Index, Integer, JSON, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin

# 상태: pending(대기) processing(처리 중) completed(완료) partial(부분/검토 필요) failed(실패)
OCR_STATUSES = ("pending", "processing", "completed", "partial", "failed")
# 전처리 파이프라인 버전 — 전처리 정책 변경 시 이전 결과 무조건 재사용 금지 규칙의 키
PREPROCESS_VERSION = "pp2"  # pp2: OSD/제한 후보 기반 회전 보정 추가 — pp1 결과 재사용 금지


class OcrJob(Base, TimestampMixin):
    __tablename__ = "ocr_jobs"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), nullable=False, index=True)
    uploaded_file_id: Mapped[int] = mapped_column(ForeignKey("uploaded_files.id"), nullable=False, index=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending", index=True)
    engine: Mapped[str | None] = mapped_column(String(30), nullable=True)  # tesseract / pdf_text
    engine_version: Mapped[str | None] = mapped_column(String(40), nullable=True)
    languages: Mapped[str] = mapped_column(String(40), nullable=False, default="kor+eng")
    # 재사용 키: 엔진+버전+언어+전처리 버전 — 하나라도 다르면 기존 결과 재사용 금지
    settings_key: Mapped[str] = mapped_column(String(120), nullable=False)

    total_pages: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processed_pages: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    full_text: Mapped[str | None] = mapped_column(Text, nullable=True)  # 최대 저장 크기 제한 적용
    pages: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    # 페이지: {page, method, text, char_count, confidence|null, warning|null, error|null, elapsed_ms}
    confidence: Mapped[float | None] = mapped_column(nullable=True)  # 문서 평균(측정 불가 시 null)
    warnings: Mapped[list] = mapped_column(JSON, default=list, nullable=False)

    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    started_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    finished_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    elapsed_ms: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    __table_args__ = (
        Index("ix_ocr_jobs_file_settings", "uploaded_file_id", "settings_key"),
        Index("ix_ocr_jobs_ws_created", "workspace_id", "created_at"),
    )
