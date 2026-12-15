"""인증 API — 회원가입/로그인/토큰 갱신/로그아웃/내 정보/비밀번호 변경."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.db.session import get_db
from app.schemas.auth import (
    LoginRequest,
    PasswordChangeRequest,
    RefreshRequest,
    RegisterRequest,
    TokenResponse,
    UserResponse,
)
from app.services.core.auth import (
    authenticate_user,
    change_password,
    get_user_workspaces,
    issue_tokens,
    logout_user,
    refresh_tokens,
    register_user,
)

router = APIRouter(prefix="/auth", tags=["auth"])


def _user_response(user, db: Session) -> UserResponse:
    return UserResponse(
        id=user.id,
        email=user.email,
        display_name=user.display_name,
        status=user.status,
        workspaces=get_user_workspaces(db, user),
        is_demo=bool(getattr(user, 'is_demo', False)),
    )


@router.post("/register", response_model=UserResponse, status_code=201)
def register(req: RegisterRequest, db: Session = Depends(get_db)) -> UserResponse:
    """회원가입 — 사용자 + 기본 워크스페이스 + owner 멤버십 생성."""
    user = register_user(db, req)
    return _user_response(user, db)


@router.post("/login", response_model=TokenResponse)
def login(req: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """로그인 — access/refresh 토큰 발급."""
    user = authenticate_user(db, req.email, req.password)
    return issue_tokens(user)


@router.post("/refresh", response_model=TokenResponse)
def refresh(req: RefreshRequest, db: Session = Depends(get_db)) -> TokenResponse:
    """리프레시 토큰으로 새 토큰 쌍 발급."""
    return refresh_tokens(db, req.refresh_token)


@router.post("/logout", status_code=204)
def logout(current_user: CurrentUser, db: Session = Depends(get_db)) -> None:
    """로그아웃 — 해당 사용자의 발급 토큰 전부 무효화."""
    logout_user(db, current_user)


@router.get("/me", response_model=UserResponse)
def me(current_user: CurrentUser, db: Session = Depends(get_db)) -> UserResponse:
    """현재 사용자 정보 + 소속 워크스페이스 목록."""
    return _user_response(current_user, db)


@router.post("/password", status_code=204)
def password_change(
    req: PasswordChangeRequest,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> None:
    """비밀번호 변경 — 성공 시 기존 토큰 무효화, 재로그인 필요."""
    change_password(db, current_user, req.current_password, req.new_password)
