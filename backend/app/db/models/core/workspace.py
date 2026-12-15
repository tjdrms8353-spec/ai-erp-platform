"""workspaces / memberships / module_settings 테이블."""
import enum

from sqlalchemy import JSON, Boolean, ForeignKey, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin


class WorkspaceType(str, enum.Enum):
    PERSONAL = "PERSONAL"
    SOLE_PROPRIETOR = "SOLE_PROPRIETOR"
    COMPANY = "COMPANY"


class Workspace(Base, TimestampMixin):
    __tablename__ = "workspaces"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    type: Mapped[str] = mapped_column(String(30), nullable=False, index=True)
    industry: Mapped[str | None] = mapped_column(String(100), nullable=True)
    purpose: Mapped[str | None] = mapped_column(String(255), nullable=True)
    settings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    # 데모 워크스페이스 식별 — 운영 데이터와 분리 표시·정리 대상 구분
    is_demo: Mapped[bool] = mapped_column(default=False, server_default="0", nullable=False)

    owner = relationship("User", foreign_keys=[owner_id])
    memberships = relationship("Membership", back_populates="workspace")


class MemberRole(str, enum.Enum):
    OWNER = "owner"
    ADMIN = "admin"
    MEMBER = "member"
    VIEWER = "viewer"


class Membership(Base, TimestampMixin):
    __tablename__ = "memberships"
    __table_args__ = (UniqueConstraint("workspace_id", "user_id", name="uq_membership_ws_user"),)

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)

    workspace = relationship("Workspace", back_populates="memberships")
    user = relationship("User")


class ModuleSetting(Base, TimestampMixin):
    __tablename__ = "module_settings"
    __table_args__ = (
        UniqueConstraint("workspace_id", "module_code", name="uq_module_setting_ws_code"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(
        ForeignKey("workspaces.id"), nullable=False, index=True
    )
    module_code: Mapped[str] = mapped_column(String(50), nullable=False)
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    config: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
