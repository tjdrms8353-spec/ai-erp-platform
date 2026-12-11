"""외부 ERP 연동 주체 및 영속 스냅샷 모델 — 7단계."""
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


def utcnow_naive() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


class IntegrationClient(Base):
    """외부 연동 주체. 원문 토큰은 저장하지 않고 해시만 저장한다."""

    __tablename__ = "integration_clients"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(100), nullable=False, unique=True, index=True)
    token_hash: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    allowed_workspace_ids: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rate_limit_per_minute: Mapped[int] = mapped_column(Integer, default=60, nullable=False)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow_naive, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow_naive, onupdate=utcnow_naive, nullable=False)


class IntegrationSnapshot(Base):
    """외부 연동 스냅샷. rows_json은 해당 시점의 읽기 전용 데이터 묶음."""

    __tablename__ = "integration_snapshots"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    snapshot_id: Mapped[str] = mapped_column(String(80), nullable=False, unique=True, index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("integration_clients.id"), nullable=False, index=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), nullable=False, index=True)
    as_of_date: Mapped[str] = mapped_column(String(10), nullable=False)
    rows_json: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow_naive, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)


class IntegrationRateWindow(Base):
    """분 단위 요청 카운터 — DB 공유 저장소라 다중 워커/프로세스에서도 제한이 유지된다."""

    __tablename__ = "integration_rate_windows"
    __table_args__ = (UniqueConstraint("client_id", "window_minute", name="uq_integration_rate_window"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("integration_clients.id"), nullable=False, index=True)
    window_minute: Mapped[int] = mapped_column(Integer, nullable=False)
    count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
