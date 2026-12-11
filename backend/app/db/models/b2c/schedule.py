"""personal_schedules / personal_todos — 개인 일정·할 일.

일정: start_at/end_at은 naive UTC 저장(기존 mixin과 동일 정책), all_day 플래그 지원.
할 일: status(pending/done) + priority(low/normal/high), 완료 시 completed_at 기록.
"""
import enum
from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin


class PersonalSchedule(Base, TimestampMixin):
    __tablename__ = "personal_schedules"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    start_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    end_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    all_day: Mapped[bool] = mapped_column(default=False, nullable=False)
    memo: Mapped[str | None] = mapped_column(String(1000), nullable=True)


class TodoStatus(str, enum.Enum):
    PENDING = "pending"
    DONE = "done"


class TodoPriority(str, enum.Enum):
    LOW = "low"
    NORMAL = "normal"
    HIGH = "high"


class PersonalTodo(Base, TimestampMixin):
    __tablename__ = "personal_todos"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(
        String(20), default=TodoStatus.PENDING.value, nullable=False, index=True
    )
    priority: Mapped[str] = mapped_column(
        String(10), default=TodoPriority.NORMAL.value, nullable=False
    )
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
