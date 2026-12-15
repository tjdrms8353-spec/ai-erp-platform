"""인증 서비스 — 회원가입/로그인/토큰 갱신/로그아웃/비밀번호 변경.

회원가입 시 사용자 + 기본 워크스페이스 + owner 멤버십을 함께 생성한다.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.security import (
    create_access_token,
    create_refresh_token,
    decode_token,
    hash_password,
    verify_password,
)
from app.db.models.core import MemberRole, Membership, User, UserStatus, Workspace
from app.schemas.auth import RegisterRequest, TokenResponse
from app.services.core.workspace import seed_default_modules


class AuthConflictError(AppError):
    def __init__(self, detail: str):
        super().__init__(detail=detail, code="AUTH_CONFLICT", status_code=409)


class AuthCredentialError(AppError):
    def __init__(self, detail: str = "이메일 또는 비밀번호가 올바르지 않습니다"):
        super().__init__(detail=detail, code="AUTH_CREDENTIALS_INVALID", status_code=401)


def issue_tokens(user: User) -> TokenResponse:
    return TokenResponse(
        access_token=create_access_token(user.id, user.token_version),
        refresh_token=create_refresh_token(user.id, user.token_version),
    )


def register_user(db: Session, req: RegisterRequest) -> User:
    """회원가입: 사용자 생성 + 기본 워크스페이스 + owner 멤버십."""
    existing = db.scalar(select(User).where(User.email == req.email))
    if existing:
        raise AuthConflictError("이미 사용 중인 이메일입니다")

    user = User(
        email=req.email,
        password_hash=hash_password(req.password),
        display_name=req.display_name,
        status=UserStatus.ACTIVE.value,
    )
    db.add(user)
    db.flush()

    ws_name = req.workspace_name or f"{req.display_name}의 워크스페이스"
    workspace = Workspace(name=ws_name, type=req.workspace_type, owner_id=user.id)
    db.add(workspace)
    db.flush()

    db.add(Membership(workspace_id=workspace.id, user_id=user.id, role=MemberRole.OWNER.value))
    seed_default_modules(db, workspace)
    db.commit()
    db.refresh(user)
    return user


def authenticate_user(db: Session, email: str, password: str) -> User:
    """로그인 자격 검증. 실패 시 동일 오류(계정 존재 여부 노출 방지)."""
    user = db.scalar(select(User).where(User.email == email))
    if not user or not verify_password(password, user.password_hash):
        raise AuthCredentialError()
    if not user.is_active or user.status == UserStatus.DISABLED.value:
        raise AppError(detail="비활성화된 계정입니다", code="USER_DISABLED", status_code=403)
    return user


def refresh_tokens(db: Session, refresh_token: str) -> TokenResponse:
    """리프레시 토큰으로 새 토큰 쌍 발급. tv 불일치 시 거부."""
    claims = decode_token(refresh_token, expected_type="refresh")
    user = db.get(User, int(claims["sub"]))
    if not user or user.token_version != claims.get("tv"):
        raise AppError(detail="유효하지 않거나 폐기된 토큰입니다", code="TOKEN_REVOKED", status_code=401)
    if getattr(user, "is_demo", False):
        from app.services.demo import check_demo_user_active
        check_demo_user_active(user)  # 만료 데모는 토큰 갱신도 차단 — 세션 연장 불가
    return issue_tokens(user)


def logout_user(db: Session, user: User) -> None:
    """로그아웃: token_version을 올려 기존 토큰을 모두 무효화."""
    user.token_version += 1
    db.add(user)
    db.commit()


def change_password(db: Session, user: User, current_password: str, new_password: str) -> None:
    """비밀번호 변경 후 기존 토큰 전부 무효화(재로그인 필요)."""
    if not verify_password(current_password, user.password_hash):
        raise AuthCredentialError("현재 비밀번호가 올바르지 않습니다")
    user.password_hash = hash_password(new_password)
    user.token_version += 1
    db.add(user)
    db.commit()


def get_user_workspaces(db: Session, user: User) -> list[dict]:
    """사용자가 속한 워크스페이스 목록(역할 포함)."""
    rows = db.execute(
        select(Workspace, Membership.role)
        .join(Membership, Membership.workspace_id == Workspace.id)
        .where(Membership.user_id == user.id)
    ).all()
    return [
        {"id": ws.id, "name": ws.name, "type": ws.type, "role": role}
        for ws, role in rows
    ]
