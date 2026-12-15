"""워크스페이스/멤버/초대/모듈 서비스.

권한 매트릭스(API_SPEC):
- 조회(GET): 멤버 전원(viewer 포함)
- 워크스페이스 설정·멤버 관리·초대·모듈 설정: owner 전용
  (admin은 '워크스페이스 설정·멤버 관리 제외 전체 관리'이므로 제외)
"""
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import get_settings
from app.core.exceptions import AppError, ForbiddenError, NotFoundError, ValidationAppError
from app.core.modules import modules_for_type
from app.db.models.core import (
    Invitation,
    InvitationStatus,
    MemberRole,
    Membership,
    ModuleSetting,
    User,
    Workspace,
)


def _utcnow() -> datetime:
    # MySQL/TiDB DATETIME은 tz 미저장 → naive UTC 통일
    return datetime.now(timezone.utc).replace(tzinfo=None)


def seed_default_modules(db: Session, workspace: Workspace) -> None:
    """워크스페이스 유형에 맞는 기본 모듈 설정을 생성한다."""
    for code in modules_for_type(workspace.type):
        db.add(ModuleSetting(workspace_id=workspace.id, module_code=code, enabled=True))


def create_workspace(db: Session, user: User, name: str, ws_type: str,
                     industry: str | None = None, purpose: str | None = None) -> Workspace:
    """워크스페이스 생성 + 요청자를 owner로 등록 + 기본 모듈 시드."""
    from app.services.demo import block_demo_restricted
    block_demo_restricted(user, "워크스페이스 생성")  # 데모의 추가 워크스페이스 생성 차단 — 정리 범위 이탈 방지
    workspace = Workspace(
        name=name, type=ws_type, industry=industry, purpose=purpose, owner_id=user.id
    )
    db.add(workspace)
    db.flush()
    db.add(Membership(workspace_id=workspace.id, user_id=user.id, role=MemberRole.OWNER.value))
    seed_default_modules(db, workspace)
    write_audit(
        db, "workspace.create", workspace_id=workspace.id, user_id=user.id,
        entity_type="workspace", entity_id=workspace.id,
        summary={"name": name, "type": ws_type},
    )
    db.commit()
    db.refresh(workspace)
    return workspace


def list_user_workspaces(db: Session, user: User) -> list[Workspace]:
    """사용자가 속한 워크스페이스 목록."""
    return list(
        db.scalars(
            select(Workspace)
            .join(Membership, Membership.workspace_id == Workspace.id)
            .where(Membership.user_id == user.id)
            .order_by(Workspace.id)
        ).all()
    )


def member_count(db: Session, workspace_id: int) -> int:
    return db.scalar(
        select(func.count()).select_from(Membership).where(Membership.workspace_id == workspace_id)
    ) or 0


def update_workspace(db: Session, workspace: Workspace, actor: User,
                     name=None, industry=None, purpose=None, settings=None) -> Workspace:
    changes = {}
    if name is not None:
        changes["name"] = name
        workspace.name = name
    if industry is not None:
        changes["industry"] = industry
        workspace.industry = industry
    if purpose is not None:
        changes["purpose"] = purpose
        workspace.purpose = purpose
    if settings is not None:
        changes["settings"] = settings
        workspace.settings = settings
    db.add(workspace)
    write_audit(
        db, "workspace.update", workspace_id=workspace.id, user_id=actor.id,
        entity_type="workspace", entity_id=workspace.id, summary=changes,
    )
    db.commit()
    db.refresh(workspace)
    return workspace


def list_members(db: Session, workspace_id: int) -> list[tuple[Membership, User]]:
    rows = db.execute(
        select(Membership, User)
        .join(User, User.id == Membership.user_id)
        .where(Membership.workspace_id == workspace_id)
        .order_by(Membership.id)
    ).all()
    return [(m, u) for m, u in rows]


def update_member(db: Session, workspace: Workspace, actor: User,
                  target_user_id: int, role: str | None, remove: bool) -> None:
    """멤버 역할 변경 또는 제거(owner 전용).

    - 대상은 해당 워크스페이스 멤버여야 함
    - 워크스페이스 owner(owner_id)의 역할 변경·제거 불가(소유권 이전은 별도 플로우)
    """
    if remove and role is not None:
        raise ValidationAppError("role과 remove는 동시에 지정할 수 없습니다")
    if not remove and role is None:
        raise ValidationAppError("변경할 role을 지정하거나 remove=true를 보내야 합니다")

    membership = db.scalar(
        select(Membership).where(
            Membership.workspace_id == workspace.id,
            Membership.user_id == target_user_id,
        )
    )
    if not membership:
        raise NotFoundError("해당 워크스페이스의 멤버가 아닙니다")
    if target_user_id == workspace.owner_id:
        raise ValidationAppError("워크스페이스 소유자의 역할은 변경하거나 제거할 수 없습니다")

    if remove:
        write_audit(
            db, "member.remove", workspace_id=workspace.id, user_id=actor.id,
            entity_type="membership", entity_id=membership.id,
            summary={"target_user_id": target_user_id, "prev_role": membership.role},
        )
        db.delete(membership)
    else:
        prev = membership.role
        membership.role = role
        db.add(membership)
        write_audit(
            db, "member.role_change", workspace_id=workspace.id, user_id=actor.id,
            entity_type="membership", entity_id=membership.id,
            summary={"target_user_id": target_user_id, "prev_role": prev, "role": role},
        )
    db.commit()


def create_invite(db: Session, workspace: Workspace, actor: User,
                  email: str, role: str) -> Invitation:
    """만료형 초대 링크 생성. MVP는 이메일 발송 없이 토큰(링크)을 반환한다."""
    from app.services.demo import block_demo_restricted
    block_demo_restricted(actor, "구성원 초대")

    # 이미 멤버인 이메일인지 확인
    existing_member = db.scalar(
        select(Membership)
        .join(User, User.id == Membership.user_id)
        .where(Membership.workspace_id == workspace.id, User.email == email)
    )
    if existing_member:
        raise AppError(detail="이미 워크스페이스 멤버입니다", code="ALREADY_MEMBER", status_code=409)

    pending = db.scalar(
        select(Invitation).where(
            Invitation.workspace_id == workspace.id,
            Invitation.email == email,
            Invitation.status == InvitationStatus.PENDING.value,
        )
    )
    if pending:
        raise AppError(detail="이미 발송된 초대가 있습니다", code="INVITE_DUPLICATE", status_code=409)

    invite = Invitation(
        workspace_id=workspace.id,
        email=email,
        role=role,
        token=secrets.token_urlsafe(24),
        expires_at=_utcnow() + timedelta(days=get_settings().invite_expire_days),
        status=InvitationStatus.PENDING.value,
    )
    db.add(invite)
    db.flush()
    write_audit(
        db, "invite.create", workspace_id=workspace.id, user_id=actor.id,
        entity_type="invitation", entity_id=invite.id,
        summary={"email": email, "role": role},
    )
    db.commit()
    db.refresh(invite)
    return invite


def list_invites(db: Session, workspace_id: int) -> list[Invitation]:
    return list(
        db.scalars(
            select(Invitation)
            .where(Invitation.workspace_id == workspace_id)
            .order_by(Invitation.id.desc())
        ).all()
    )


def accept_invite(db: Session, user: User, token: str) -> tuple[Invitation, Workspace]:
    """초대 수락 — 토큰 검증 후 멤버십 생성.

    초대 이메일과 로그인 사용자 이메일이 일치해야 한다.
    """
    from app.services.demo import block_demo_restricted
    block_demo_restricted(user, "워크스페이스 초대 수락")

    invite = db.scalar(select(Invitation).where(Invitation.token == token))
    if not invite:
        raise NotFoundError("초대를 찾을 수 없습니다")
    if invite.status != InvitationStatus.PENDING.value:
        raise AppError(detail="이미 처리된 초대입니다", code="INVITE_NOT_PENDING", status_code=410)
    if invite.expires_at < _utcnow():
        invite.status = InvitationStatus.EXPIRED.value
        db.add(invite)
        db.commit()
        raise AppError(detail="만료된 초대입니다", code="INVITE_EXPIRED", status_code=410)
    if invite.email.lower() != user.email.lower():
        raise ForbiddenError("초대받은 이메일과 로그인 계정이 일치하지 않습니다")

    existing = db.scalar(
        select(Membership).where(
            Membership.workspace_id == invite.workspace_id,
            Membership.user_id == user.id,
        )
    )
    if existing:
        raise AppError(detail="이미 워크스페이스 멤버입니다", code="ALREADY_MEMBER", status_code=409)

    db.add(Membership(workspace_id=invite.workspace_id, user_id=user.id, role=invite.role))
    invite.status = InvitationStatus.ACCEPTED.value
    db.add(invite)
    write_audit(
        db, "invite.accept", workspace_id=invite.workspace_id, user_id=user.id,
        entity_type="invitation", entity_id=invite.id, summary={"role": invite.role},
    )
    db.commit()
    workspace = db.get(Workspace, invite.workspace_id)
    return invite, workspace


def revoke_invite(db: Session, actor: User, invite_id: int) -> None:
    """초대 취소 — 해당 워크스페이스 owner만 가능."""
    invite = db.get(Invitation, invite_id)
    if not invite:
        raise NotFoundError("초대를 찾을 수 없습니다")

    membership = db.scalar(
        select(Membership).where(
            Membership.workspace_id == invite.workspace_id,
            Membership.user_id == actor.id,
        )
    )
    if not membership or membership.role != MemberRole.OWNER.value:
        raise ForbiddenError()
    if invite.status != InvitationStatus.PENDING.value:
        raise AppError(detail="대기 중인 초대만 취소할 수 있습니다", code="INVITE_NOT_PENDING", status_code=409)

    invite.status = InvitationStatus.REVOKED.value
    db.add(invite)
    write_audit(
        db, "invite.revoke", workspace_id=invite.workspace_id, user_id=actor.id,
        entity_type="invitation", entity_id=invite.id,
    )
    db.commit()


def list_modules(db: Session, workspace: Workspace) -> list[dict]:
    """해당 유형에서 사용 가능한 모듈 + 활성 상태."""
    allowed = modules_for_type(workspace.type)
    settings = {
        s.module_code: s
        for s in db.scalars(
            select(ModuleSetting).where(ModuleSetting.workspace_id == workspace.id)
        ).all()
    }
    return [
        {
            "module_code": code,
            "label": m["label"],
            "enabled": settings[code].enabled if code in settings else True,
            "config": settings[code].config if code in settings else {},
        }
        for code, m in allowed.items()
    ]


def update_module(db: Session, workspace: Workspace, actor: User,
                  code: str, enabled: bool, config: dict) -> ModuleSetting:
    """모듈 활성/비활성·설정 변경(owner 전용). 유형에 맞지 않는 모듈은 거부."""
    if code not in modules_for_type(workspace.type):
        raise ValidationAppError("이 워크스페이스 유형에서 사용할 수 없는 모듈입니다")

    setting = db.scalar(
        select(ModuleSetting).where(
            ModuleSetting.workspace_id == workspace.id,
            ModuleSetting.module_code == code,
        )
    )
    if not setting:
        setting = ModuleSetting(workspace_id=workspace.id, module_code=code)
    setting.enabled = enabled
    setting.config = config
    db.add(setting)
    db.flush()
    write_audit(
        db, "module.update", workspace_id=workspace.id, user_id=actor.id,
        entity_type="module_setting", entity_id=setting.id,
        summary={"module_code": code, "enabled": enabled},
    )
    db.commit()
    db.refresh(setting)
    return setting
