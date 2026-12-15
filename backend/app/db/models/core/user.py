"""users 테이블 — 사용자 계정."""
import enum

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin


class UserStatus(str, enum.Enum):
    ACTIVE = "active"
    INVITED = "invited"
    DISABLED = "disabled"


class User(Base, TimestampMixin):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    email: Mapped[str] = mapped_column(String(320), unique=True, nullable=False, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    display_name: Mapped[str] = mapped_column(String(100), nullable=False)
    status: Mapped[str] = mapped_column(
        String(20), default=UserStatus.ACTIVE.value, nullable=False
    )
    # 로그아웃/비밀번호 변경 시 기존 발급 토큰 무효화용 버전 카운터
    token_version: Mapped[int] = mapped_column(default=0, server_default="0", nullable=False)
    # 비밀번호 재설정/변경 정책용 (2단계-3에서 사용)
    password_changed_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    reset_token_hash: Mapped[str | None] = mapped_column(String(255), nullable=True)
    reset_token_expires_at: Mapped[str | None] = mapped_column(String(40), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    # 원클릭 데모 계정 식별·만료 — 데모 제한 서버 강제용
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False, server_default="0", nullable=False)
    demo_expires_at: Mapped[object] = mapped_column(DateTime(timezone=True), nullable=True)
