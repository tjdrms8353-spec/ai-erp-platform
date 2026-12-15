"""FastAPI 공통 의존성 — 현재 사용자 인증, 워크스페이스 멤버십·역할·모듈 검증."""
from typing import Annotated

from fastapi import Depends, Header
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.modules import modules_for_type
from app.core.rbac import role_at_least
from app.core.security import decode_token
from app.db.models.core import (
    MemberRole,
    Membership,
    ModuleSetting,
    User,
    UserStatus,
    Workspace,
)
from app.db.session import get_db


def get_current_user(
    authorization: Annotated[str | None, Header()] = None,
    db: Session = Depends(get_db),
) -> User:
    """Authorization: Bearer <token> 헤더를 검증하고 사용자를 반환한다.

    토큰의 tv(token_version)가 현재 값과 다르면 폐기된 토큰으로 거부한다.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise AppError(detail="인증 토큰이 필요합니다", code="TOKEN_REQUIRED", status_code=401)
    claims = decode_token(authorization[7:], expected_type="access")

    user = db.get(User, int(claims["sub"]))
    if not user or user.token_version != claims.get("tv"):
        raise AppError(detail="유효하지 않거나 폐기된 토큰입니다", code="TOKEN_REVOKED", status_code=401)
    if not user.is_active or user.status == UserStatus.DISABLED.value:
        raise AppError(detail="비활성화된 계정입니다", code="USER_DISABLED", status_code=403)
    if user.is_demo:
        from app.services.demo import check_demo_user_active
        check_demo_user_active(user)  # 만료 데모 세션 차단
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_membership(
    workspace_id: int,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> Membership:
    """path의 workspace_id에 대한 요청 사용자의 멤버십을 반환한다.

    멤버가 아니면 404 — 워크스페이스 존재 여부를 외부에 노출하지 않는다.
    """
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise NotFoundError("워크스페이스를 찾을 수 없습니다")
    membership = db.scalar(
        select(Membership).where(
            Membership.workspace_id == workspace_id,
            Membership.user_id == current_user.id,
        )
    )
    if not membership:
        raise NotFoundError("워크스페이스를 찾을 수 없습니다")
    return membership


CurrentMembership = Annotated[Membership, Depends(get_membership)]


def require_role(min_role: MemberRole):
    """최소 역할을 요구하는 의존성 팩토리(경로 workspace_id 기준). 미달 시 403."""

    def dep(membership: CurrentMembership) -> Membership:
        if not role_at_least(membership.role, min_role):
            raise ForbiddenError()
        return membership

    return dep


def _resolve_membership(db: Session, workspace_id: int, user_id: int) -> Membership:
    ws = db.get(Workspace, workspace_id)
    if not ws:
        raise NotFoundError("워크스페이스를 찾을 수 없습니다")
    membership = db.scalar(
        select(Membership).where(
            Membership.workspace_id == workspace_id,
            Membership.user_id == user_id,
        )
    )
    if not membership:
        raise NotFoundError("워크스페이스를 찾을 수 없습니다")
    return membership


def get_ws_membership(
    current_user: CurrentUser,
    db: Session = Depends(get_db),
    x_workspace_id: Annotated[int | None, Header()] = None,
) -> Membership:
    """X-Workspace-Id 헤더로 활성 워크스페이스를 지정받아 멤버십을 반환한다.

    도메인 리소스 API(/customers 등)에서 사용. 비멤버는 404.
    """
    if x_workspace_id is None:
        raise ValidationAppError("X-Workspace-Id 헤더가 필요합니다")
    return _resolve_membership(db, x_workspace_id, current_user.id)


WsMembership = Annotated[Membership, Depends(get_ws_membership)]


def require_module(code: str, min_role: MemberRole = MemberRole.VIEWER):
    """모듈 활성 + 최소 역할 검증 의존성(X-Workspace-Id 헤더 기준).

    - 역할 미달: 403 FORBIDDEN
    - 워크스페이스 유형에 없는 모듈이거나 비활성화된 모듈: 403 MODULE_DISABLED
    """

    def dep(membership: WsMembership, db: Session = Depends(get_db)) -> Membership:
        if not role_at_least(membership.role, min_role):
            raise ForbiddenError()
        ws = membership.workspace
        if code not in modules_for_type(ws.type):
            raise AppError(
                detail="이 워크스페이스 유형에서 사용할 수 없는 모듈입니다",
                code="MODULE_DISABLED",
                status_code=403,
            )
        setting = db.scalar(
            select(ModuleSetting).where(
                ModuleSetting.workspace_id == ws.id,
                ModuleSetting.module_code == code,
            )
        )
        if setting is not None and not setting.enabled:
            raise AppError(detail="비활성화된 모듈입니다", code="MODULE_DISABLED", status_code=403)
        return membership

    return dep
