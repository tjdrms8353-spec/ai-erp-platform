"""초대 API — 초대 수락(/invites/{token}/accept)과 취소(/invites/{id})."""
from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser
from app.db.session import get_db
from app.schemas.workspace import InviteAcceptResponse
from app.services.core import workspace as ws_svc

router = APIRouter(prefix="/invites", tags=["invites"])


@router.post("/{token}/accept", response_model=InviteAcceptResponse)
def accept_invite(
    token: str,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> InviteAcceptResponse:
    """초대 수락 — 로그인 필요, 초대 이메일과 계정 이메일이 일치해야 한다."""
    invite, workspace = ws_svc.accept_invite(db, current_user, token)
    return InviteAcceptResponse(
        workspace_id=workspace.id, workspace_name=workspace.name, role=invite.role
    )


@router.delete("/{invite_id}", status_code=204)
def revoke_invite(
    invite_id: int,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
) -> None:
    """초대 취소 — 해당 워크스페이스 owner만 가능."""
    ws_svc.revoke_invite(db, current_user, invite_id)
