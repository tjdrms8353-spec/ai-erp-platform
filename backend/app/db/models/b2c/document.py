"""personal_documents — 개인 문서 보관(메타데이터).

file_id는 4단계 공통 파일 업로드(uploaded_files) 구현 후 FK 연결 예정 — 현재는 메타데이터만 관리.
"""
from datetime import date

from sqlalchemy import JSON, Date, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin


class PersonalDocument(Base, TimestampMixin):
    __tablename__ = "personal_documents"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    file_id: Mapped[int | None] = mapped_column(
        ForeignKey("uploaded_files.id"), nullable=True
    )  # c4f1a2b3d4e5 마이그레이션에서 FK 연결 완료 — 모델 선언 정합
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    doc_category: Mapped[str | None] = mapped_column(String(50), nullable=True, index=True)
    doc_date: Mapped[date | None] = mapped_column(Date, nullable=True)  # 문서상 날짜
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    tags: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    expires_at: Mapped[date | None] = mapped_column(Date, nullable=True)
