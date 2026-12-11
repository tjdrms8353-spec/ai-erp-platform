"""워크스페이스 API — 생성/목록/상세/설정, 멤버, 초대, 모듈.

권한: 조회는 멤버 전원(viewer+), 설정·멤버·초대·모듈 변경은 owner 전용(API_SPEC).
"""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import CurrentMembership, CurrentUser, require_role
from app.core.modules import MODULE_REGISTRY
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.workspace import (
    InviteCreateRequest,
    InviteResponse,
    MemberResponse,
    MemberUpdateRequest,
    ModuleResponse,
    ModuleUpdateRequest,
    WorkspaceCreateRequest,
    WorkspaceResponse,
    WorkspaceUpdateRequest,
)
from app.services.core import workspace as ws_svc

router = APIRouter(prefix="/workspaces", tags=["workspaces"])

# owner 전용 의존성 — 워크스페이스 설정·멤버 관리·초대·모듈 변경에 사용
OwnerOnly = require_role(MemberRole.OWNER)


def _ws_response(membership: Membership, db: Session) -> WorkspaceResponse:
    ws = membership.workspace
    return WorkspaceResponse(
        id=ws.id,
        name=ws.name,
        type=ws.type,
        industry=ws.industry,
        purpose=ws.purpose,
        settings=ws.settings or {},
        owner_id=ws.owner_id,
        role=membership.role,
        member_count=ws_svc.member_count(db, ws.id),
        created_at=ws.created_at,
    )


def _invite_response(invite) -> InviteResponse:
    return InviteResponse(
        id=invite.id,
        workspace_id=invite.workspace_id,
        email=invite.email,
        role=invite.role,
        token=invite.token,
        expires_at=invite.expires_at,
        status=invite.status,
        created_at=invite.created_at,
    )


@router.post("", response_model=WorkspaceResponse, status_code=201)
def create_workspace(
    req: WorkspaceCreateRequest,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    """워크스페이스 생성(온보딩: 업종·사용 목적 포함). 생성자는 owner."""
    ws = ws_svc.create_workspace(
        db, current_user, req.name, req.type, req.industry, req.purpose
    )
    membership = db.query(Membership).filter_by(
        workspace_id=ws.id, user_id=current_user.id
    ).one()
    return _ws_response(membership, db)


@router.get("", response_model=list[WorkspaceResponse])
def list_workspaces(current_user: CurrentUser, db: Session = Depends(get_db)) -> list[WorkspaceResponse]:
    """내 워크스페이스 목록."""
    result = []
    for ws in ws_svc.list_user_workspaces(db, current_user):
        membership = db.query(Membership).filter_by(
            workspace_id=ws.id, user_id=current_user.id
        ).one()
        result.append(_ws_response(membership, db))
    return result


@router.get("/{workspace_id}", response_model=WorkspaceResponse)
def get_workspace(membership: CurrentMembership, db: Session = Depends(get_db)) -> WorkspaceResponse:
    """워크스페이스 상세 — 멤버 전원 조회 가능."""
    return _ws_response(membership, db)


@router.patch("/{workspace_id}", response_model=WorkspaceResponse)
def update_workspace(
    req: WorkspaceUpdateRequest,
    current_user: CurrentUser,
    membership: Membership = Depends(OwnerOnly),
    db: Session = Depends(get_db),
) -> WorkspaceResponse:
    """워크스페이스 설정/업종/목적 수정 — owner 전용."""
    ws_svc.update_workspace(
        db, membership.workspace, current_user,
        name=req.name, industry=req.industry, purpose=req.purpose, settings=req.settings,
    )
    return _ws_response(membership, db)


@router.get("/{workspace_id}/members", response_model=list[MemberResponse])
def list_members(membership: CurrentMembership, db: Session = Depends(get_db)) -> list[MemberResponse]:
    """멤버 목록 — 멤버 전원 조회 가능."""
    return [
        MemberResponse(
            user_id=u.id, email=u.email, display_name=u.display_name,
            role=m.role, joined_at=m.created_at,
        )
        for m, u in ws_svc.list_members(db, membership.workspace_id)
    ]


@router.patch("/{workspace_id}/members/{user_id}", status_code=204)
def update_member(
    req: MemberUpdateRequest,
    user_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(OwnerOnly),
    db: Session = Depends(get_db),
) -> None:
    """멤버 역할 변경 또는 제거 — owner 전용. 소유자(owner_id) 변경/제거 불가."""
    ws_svc.update_member(db, membership.workspace, current_user, user_id, req.role, req.remove)


@router.get("/{workspace_id}/invites", response_model=list[InviteResponse])
def list_invites(
    membership: Membership = Depends(OwnerOnly),
    db: Session = Depends(get_db),
) -> list[InviteResponse]:
    """초대 목록 — owner 전용."""
    return [_invite_response(i) for i in ws_svc.list_invites(db, membership.workspace_id)]


@router.post("/{workspace_id}/invites", response_model=InviteResponse, status_code=201)
def create_invite(
    req: InviteCreateRequest,
    current_user: CurrentUser,
    membership: Membership = Depends(OwnerOnly),
    db: Session = Depends(get_db),
) -> InviteResponse:
    """직원 초대 — 만료형 초대 링크 생성(owner 전용).

    MVP는 이메일 발송 없이 token을 반환, 링크를 수동 공유한다.
    """
    invite = ws_svc.create_invite(db, membership.workspace, current_user, req.email, req.role)
    return _invite_response(invite)


@router.get("/{workspace_id}/modules", response_model=list[ModuleResponse])
def list_modules(membership: CurrentMembership, db: Session = Depends(get_db)) -> list[ModuleResponse]:
    """사용 가능 모듈 + 활성 상태 — 멤버 전원 조회 가능."""
    return [ModuleResponse(**m) for m in ws_svc.list_modules(db, membership.workspace)]


@router.put("/{workspace_id}/modules/{code}", response_model=ModuleResponse)
def update_module(
    req: ModuleUpdateRequest,
    code: str,
    current_user: CurrentUser,
    membership: Membership = Depends(OwnerOnly),
    db: Session = Depends(get_db),
) -> ModuleResponse:
    """모듈 활성/비활성·설정 — owner 전용. 유형에 맞지 않는 모듈은 422."""
    setting = ws_svc.update_module(
        db, membership.workspace, current_user, code, req.enabled, req.config
    )
    return ModuleResponse(
        module_code=setting.module_code,
        label=MODULE_REGISTRY[setting.module_code]["label"],
        enabled=setting.enabled,
        config=setting.config,
    )
