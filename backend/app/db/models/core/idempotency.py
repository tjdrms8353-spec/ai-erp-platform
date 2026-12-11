"""idempotency_records 테이블 — 멱등키 기반 중복 처리 방지.

POST 생성/수금/입출고 등에 사용:
- 동일 (workspace_id, key) 재요청 + 동일 payload_hash → 저장된 결과 재반환(중복 처리 방지)
- 동일 key + 다른 payload_hash → 409 IDEMPOTENCY_CONFLICT
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import _utcnow


class IdempotencyRecord(Base):
    """멱등키 레코드 — 감사 로그와 달리 워크스페이스당 키 유일."""

    __tablename__ = "idempotency_records"
    __table_args__ = (
        UniqueConstraint("workspace_id", "key", name="uq_idempotency_ws_key"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    key: Mapped[str] = mapped_column(String(128), nullable=False)
    payload_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    ref_type: Mapped[str] = mapped_column(String(30), nullable=False)  # sale_payment, inventory_adjustment 등
    ref_id: Mapped[int] = mapped_column(nullable=False)  # 처리된 리소스 id
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_utcnow, nullable=False
    )
