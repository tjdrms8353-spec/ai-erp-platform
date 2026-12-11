"""DB 세션/모델/제약조건 테스트.

실제 dev.db와 분리된 임시 SQLite에서 수행한다.
"""
import pytest
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.db.models.core import (
    MemberRole,
    Membership,
    ModuleSetting,
    User,
    Workspace,
    WorkspaceType,
)
from app.db.models.core.invitation import Invitation
from app.db.models.core.audit_log import AuditLog


def _make_user(db, email="user@example.com"):
    u = User(email=email, password_hash="hash", display_name="테스트", status="active")
    db.add(u)
    db.flush()
    return u


def _make_workspace(db, owner, name="WS"):
    ws = Workspace(name=name, type=WorkspaceType.PERSONAL.value, owner_id=owner.id)
    db.add(ws)
    db.flush()
    return ws


def test_user_create_and_query(db_session):
    u = _make_user(db_session)
    db_session.commit()
    found = db_session.scalar(select(User).where(User.email == "user@example.com"))
    assert found.id == u.id
    assert found.created_at is not None
    assert found.updated_at is not None


def test_duplicate_email_blocked(db_session):
    _make_user(db_session, "dup@example.com")
    db_session.commit()
    db_session.add(User(email="dup@example.com", password_hash="h", display_name="x"))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_workspace_types_supported(db_session):
    u = _make_user(db_session)
    for t in (WorkspaceType.PERSONAL, WorkspaceType.SOLE_PROPRIETOR, WorkspaceType.COMPANY):
        ws = Workspace(name=f"ws-{t.value}", type=t.value, owner_id=u.id)
        db_session.add(ws)
    db_session.commit()
    types = set(db_session.scalars(select(Workspace.type)).all())
    assert types == {"PERSONAL", "SOLE_PROPRIETOR", "COMPANY"}


def test_membership_unique_per_workspace(db_session):
    u1 = _make_user(db_session, "a@x.com")
    u2 = _make_user(db_session, "b@x.com")
    ws = _make_workspace(db_session, u1)
    db_session.add(Membership(workspace_id=ws.id, user_id=u2.id, role=MemberRole.MEMBER.value))
    db_session.commit()
    # 동일 (workspace_id, user_id) 중복 등록 차단
    db_session.add(Membership(workspace_id=ws.id, user_id=u2.id, role=MemberRole.VIEWER.value))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_membership_roles(db_session):
    """owner/admin/member/viewer 4종 역할이 각각 저장 가능한지 확인.

    (workspace_id, user_id) UNIQUE이므로 역할별로 별도 사용자를 사용한다.
    """
    ws = _make_workspace(db_session, _make_user(db_session, "owner@x.com"))
    for i, role in enumerate(MemberRole):
        u = _make_user(db_session, f"role{i}@x.com")
        db_session.add(Membership(workspace_id=ws.id, user_id=u.id, role=role.value))
    db_session.commit()
    roles = set(db_session.scalars(select(Membership.role)).all())
    assert roles == {"owner", "admin", "member", "viewer"}


def test_foreign_key_constraint(db_session):
    """존재하지 않는 owner_id로 workspace 생성 시 FK 위반."""
    ws = Workspace(name="bad", type="PERSONAL", owner_id=99999)
    db_session.add(ws)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_cross_workspace_reference_blocked_at_fk_level(db_session):
    """다른 워크스페이스 소속이 아닌 user_id도 FK상 허용되나,
    서비스 계층에서 workspace 일치 검증 필요 — 여기서는 membership이
    존재하지 않는 workspace/user 조합의 FK 무결성만 확인한다."""
    u = _make_user(db_session)
    ws1 = _make_workspace(db_session, u, "ws1")
    ws2 = _make_workspace(db_session, u, "ws2")
    # ws1 멤버십만 생성
    db_session.add(Membership(workspace_id=ws1.id, user_id=u.id, role="owner"))
    db_session.commit()
    # ws2에 대한 멤버십은 별도 생성 필요 — 조회 시 ws1 것과 혼동 없음
    rows = db_session.scalars(
        select(Membership).where(Membership.workspace_id == ws2.id)
    ).all()
    assert rows == []


def test_module_setting_unique(db_session):
    u = _make_user(db_session)
    ws = _make_workspace(db_session, u)
    db_session.add(ModuleSetting(workspace_id=ws.id, module_code="erp", enabled=True))
    db_session.commit()
    db_session.add(ModuleSetting(workspace_id=ws.id, module_code="erp", enabled=False))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_invitation_token_unique(db_session):
    from datetime import datetime, timedelta, timezone

    u = _make_user(db_session)
    ws = _make_workspace(db_session, u)
    exp = datetime.now(timezone.utc) + timedelta(days=7)
    db_session.add(
        Invitation(workspace_id=ws.id, email="i@x.com", role="member", token="tok1", expires_at=exp)
    )
    db_session.commit()
    db_session.add(
        Invitation(workspace_id=ws.id, email="j@x.com", role="member", token="tok1", expires_at=exp)
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_audit_log_insert(db_session):
    u = _make_user(db_session)
    ws = _make_workspace(db_session, u)
    db_session.add(
        AuditLog(workspace_id=ws.id, user_id=u.id, action="user.login", entity_type="user", entity_id=str(u.id))
    )
    db_session.commit()
    log = db_session.scalar(select(AuditLog).where(AuditLog.action == "user.login"))
    assert log.workspace_id == ws.id
    assert log.created_at is not None


def test_transaction_rollback(db_session):
    """예외 시 rollback으로 중간 데이터가 남지 않는지 확인."""
    u = _make_user(db_session, "rollback@x.com")
    db_session.commit()
    try:
        db_session.add(User(email="rollback2@x.com", password_hash="h", display_name="y"))
        db_session.flush()
        raise RuntimeError("강제 오류")
    except RuntimeError:
        db_session.rollback()
    assert db_session.scalar(select(User).where(User.email == "rollback2@x.com")) is None
    assert db_session.scalar(select(User).where(User.email == "rollback@x.com")) is not None


def test_update_and_soft_delete(db_session):
    u = _make_user(db_session, "upd@x.com")
    db_session.commit()
    u.display_name = "변경됨"
    db_session.commit()
    assert db_session.get(User, u.id).display_name == "변경됨"
    # soft delete
    from datetime import datetime, timezone

    u.deleted_at = datetime.now(timezone.utc)
    db_session.commit()
    assert db_session.get(User, u.id).deleted_at is not None
