"""uploaded_files 테이블 — B2B/B2C 공통 파일 메타데이터.

AI 분석 결과(documents/ai_runs)와 파일 메타데이터는 분리한다(4단계-2 이후).
"""
from sqlalchemy import UniqueConstraint, BigInteger, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin


class UploadedFile(Base, TimestampMixin):
    """공통 업로드 파일 — 워크스페이스 격리, 소프트 삭제(TimestampMixin.deleted_at)."""

    __tablename__ = "uploaded_files"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    uploader_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    original_name: Mapped[str] = mapped_column(String(255), nullable=False)  # 표시용 — 저장 경로에 사용 금지
    storage_key: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)  # 서버 생성 UUID 식별자
    storage_backend: Mapped[str] = mapped_column(String(20), nullable=False, default="local")
    mime_type: Mapped[str] = mapped_column(String(100), nullable=False)  # 시그니처 검증된 실제 MIME
    extension: Mapped[str] = mapped_column(String(10), nullable=False)  # 소문자, 점 제외(pdf/jpg/jpeg/png)
    size: Mapped[int] = mapped_column(BigInteger, nullable=False)  # 실제 저장된 바이트 수
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="ready")  # ready/...

    __table_args__ = (
        # 동일 워크스페이스 내 해시 중복 검사·조회용 복합 인덱스
        Index("ix_uploaded_files_ws_sha256", "workspace_id", "sha256"),
        Index("ix_uploaded_files_ws_created", "workspace_id", "created_at"),
    )


class StorageUsageCounter(Base):
    """월간 저장소 요청 카운터 — 재시작 무관 영속적 근사치(자체 제한용)."""

    __tablename__ = "storage_usage_counters"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    kind: Mapped[str] = mapped_column(String(20), nullable=False)
    month: Mapped[str] = mapped_column(String(7), nullable=False)
    count: Mapped[int] = mapped_column(BigInteger, nullable=False, default=0)

    __table_args__ = (
        UniqueConstraint("kind", "month", name="uq_storage_usage_kind_month"),
    )

