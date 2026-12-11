"""워크스페이스/멤버/초대/모듈 API 테스트.

권한 매트릭스: 조회=멤버 전원, 설정·멤버·초대·모듈 변경=owner 전용.
교차 워크스페이스 접근은 404(존재 미노출).
"""
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient

from app.db.models.core import Invitation, InvitationStatus, Membership, ModuleSetting
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client, email, **kw):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": email.split("@")[0], **kw},
    )


def _auth(client, email):
    token = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "password123"}
    ).json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _make_ws(client, headers, name="테스트WS", type_="COMPANY", **kw):
    resp = client.post(
        "/api/v1/workspaces",
        headers=headers,
        json={"name": name, "type": type_, **kw},
    )
    assert resp.status_code == 201, resp.text
    return resp.json()


def _invite_accept(client, owner_headers, ws_id, email, role="member"):
    """초대 생성 → 해당 사용자가 수락까지 수행."""
    resp = client.post(
        f"/api/v1/workspaces/{ws_id}/invites",
        headers=owner_headers,
        json={"email": email, "role": role},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["token"]
    user_headers = _auth(client, email)
    resp = client.post(f"/api/v1/invites/{token}/accept", headers=user_headers)
    assert resp.status_code == 200, resp.text
    return resp.json()


# ── 워크스페이스 CRUD ─────────────────────────────────────

def test_create_workspace(client, db_session):
    _register(client, "owner@example.com")
    headers = _auth(client, "owner@example.com")
    ws = _make_ws(client, headers, industry="제조업", purpose="ERP 도입")

    assert ws["name"] == "테스트WS" and ws["type"] == "COMPANY"
    assert ws["role"] == "owner" and ws["member_count"] == 1
    assert ws["industry"] == "제조업" and ws["purpose"] == "ERP 도입"
    # B2B 모듈이 자동 시드됨
    codes = {m.module_code for m in db_session.query(ModuleSetting).filter_by(workspace_id=ws["id"])}
    assert {"sales", "purchases", "inventory"} <= codes
    assert "accounts" not in codes  # B2C 모듈은 시드되지 않음


def test_register_seeds_modules(client, db_session):
    _register(client, "p@example.com", workspace_type="PERSONAL")
    headers = _auth(client, "p@example.com")
    ws_id = client.get("/api/v1/auth/me", headers=headers).json()["workspaces"][0]["id"]
    codes = {m.module_code for m in db_session.query(ModuleSetting).filter_by(workspace_id=ws_id)}
    assert {"accounts", "transactions"} <= codes


def test_list_workspaces(client):
    _register(client, "owner@example.com")
    headers = _auth(client, "owner@example.com")
    _make_ws(client, headers, name="회사A")
    _make_ws(client, headers, name="회사B")
    resp = client.get("/api/v1/workspaces", headers=headers)
    assert resp.status_code == 200
    names = {w["name"] for w in resp.json()}
    # 가입 시 자동 생성된 워크스페이스 + 2개
    assert {"회사A", "회사B"} <= names


def test_get_workspace_member_only(client):
    _register(client, "owner@example.com")
    _register(client, "other@example.com")
    owner = _auth(client, "owner@example.com")
    other = _auth(client, "other@example.com")
    ws = _make_ws(client, owner)

    assert client.get(f"/api/v1/workspaces/{ws['id']}", headers=owner).status_code == 200
    # 비멤버는 404(존재 미노출)
    resp = client.get(f"/api/v1/workspaces/{ws['id']}", headers=other)
    assert resp.status_code == 404


def test_update_workspace_owner_only(client):
    _register(client, "owner@example.com")
    _register(client, "m@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)
    _invite_accept(client, owner, ws["id"], "m@example.com", role="admin")
    member = _auth(client, "m@example.com")

    # admin도 워크스페이스 설정은 불가(API_SPEC)
    resp = client.patch(
        f"/api/v1/workspaces/{ws['id']}", headers=member, json={"name": "변경"}
    )
    assert resp.status_code == 403 and resp.json()["code"] == "FORBIDDEN"

    resp = client.patch(
        f"/api/v1/workspaces/{ws['id']}", headers=owner,
        json={"name": "변경된WS", "industry": "IT"},
    )
    assert resp.status_code == 200
    assert resp.json()["name"] == "변경된WS" and resp.json()["industry"] == "IT"


# ── 멤버 관리 ─────────────────────────────────────────────

def test_member_role_change_and_remove(client):
    _register(client, "owner@example.com")
    _register(client, "m@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)
    _invite_accept(client, owner, ws["id"], "m@example.com")
    member_uid = client.get("/api/v1/auth/me", headers=_auth(client, "m@example.com")).json()["id"]

    # 역할 변경
    resp = client.patch(
        f"/api/v1/workspaces/{ws['id']}/members/{member_uid}",
        headers=owner, json={"role": "admin"},
    )
    assert resp.status_code == 204
    members = client.get(f"/api/v1/workspaces/{ws['id']}/members", headers=owner).json()
    assert next(m for m in members if m["user_id"] == member_uid)["role"] == "admin"

    # 제거
    resp = client.patch(
        f"/api/v1/workspaces/{ws['id']}/members/{member_uid}",
        headers=owner, json={"remove": True},
    )
    assert resp.status_code == 204
    members = client.get(f"/api/v1/workspaces/{ws['id']}/members", headers=owner).json()
    assert all(m["user_id"] != member_uid for m in members)


def test_owner_member_immutable(client):
    _register(client, "owner@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)
    owner_uid = client.get("/api/v1/auth/me", headers=owner).json()["id"]

    for body in ({"role": "admin"}, {"remove": True}):
        resp = client.patch(
            f"/api/v1/workspaces/{ws['id']}/members/{owner_uid}", headers=owner, json=body
        )
        assert resp.status_code == 422


def test_member_management_forbidden_for_non_owner(client):
    _register(client, "owner@example.com")
    _register(client, "admin@example.com")
    _register(client, "v@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)
    _invite_accept(client, owner, ws["id"], "admin@example.com", role="admin")
    _invite_accept(client, owner, ws["id"], "v@example.com", role="viewer")
    admin = _auth(client, "admin@example.com")
    viewer = _auth(client, "v@example.com")

    viewer_uid = client.get("/api/v1/auth/me", headers=viewer).json()["id"]
    # admin도 멤버 관리 불가
    resp = client.patch(
        f"/api/v1/workspaces/{ws['id']}/members/{viewer_uid}",
        headers=admin, json={"role": "member"},
    )
    assert resp.status_code == 403
    # viewer는 멤버 목록 조회는 가능
    assert client.get(f"/api/v1/workspaces/{ws['id']}/members", headers=viewer).status_code == 200


# ── 초대 플로우 ───────────────────────────────────────────

def test_invite_create_and_accept(client):
    _register(client, "owner@example.com")
    _register(client, "staff@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)

    result = _invite_accept(client, owner, ws["id"], "staff@example.com", role="viewer")
    assert result["workspace_id"] == ws["id"] and result["role"] == "viewer"
    # 멤버 목록에 반영됨
    members = client.get(f"/api/v1/workspaces/{ws['id']}/members", headers=owner).json()
    assert any(m["email"] == "staff@example.com" for m in members)


def test_invite_duplicate_pending_409(client):
    _register(client, "owner@example.com")
    _register(client, "staff@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)
    body = {"email": "staff@example.com", "role": "member"}
    assert client.post(f"/api/v1/workspaces/{ws['id']}/invites", headers=owner, json=body).status_code == 201
    resp = client.post(f"/api/v1/workspaces/{ws['id']}/invites", headers=owner, json=body)
    assert resp.status_code == 409 and resp.json()["code"] == "INVITE_DUPLICATE"


def test_invite_existing_member_409(client):
    _register(client, "owner@example.com")
    _register(client, "m@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)
    _invite_accept(client, owner, ws["id"], "m@example.com")
    resp = client.post(
        f"/api/v1/workspaces/{ws['id']}/invites",
        headers=owner, json={"email": "m@example.com", "role": "member"},
    )
    assert resp.status_code == 409 and resp.json()["code"] == "ALREADY_MEMBER"


def test_invite_accept_wrong_email_403(client):
    _register(client, "owner@example.com")
    _register(client, "staff@example.com")
    _register(client, "other@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)
    token = client.post(
        f"/api/v1/workspaces/{ws['id']}/invites",
        headers=owner, json={"email": "staff@example.com", "role": "member"},
    ).json()["token"]
    resp = client.post(f"/api/v1/invites/{token}/accept", headers=_auth(client, "other@example.com"))
    assert resp.status_code == 403


def test_invite_expired_410(client, db_session):
    _register(client, "owner@example.com")
    _register(client, "staff@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)
    token = client.post(
        f"/api/v1/workspaces/{ws['id']}/invites",
        headers=owner, json={"email": "staff@example.com", "role": "member"},
    ).json()["token"]
    # 만료일을 과거로 조작
    invite = db_session.query(Invitation).filter_by(token=token).one()
    invite.expires_at = datetime.now(timezone.utc).replace(tzinfo=None) - timedelta(days=1)
    db_session.commit()

    resp = client.post(f"/api/v1/invites/{token}/accept", headers=_auth(client, "staff@example.com"))
    assert resp.status_code == 410 and resp.json()["code"] == "INVITE_EXPIRED"
    assert db_session.query(Invitation).filter_by(token=token).one().status == InvitationStatus.EXPIRED.value


def test_invite_revoke(client, db_session):
    _register(client, "owner@example.com")
    _register(client, "staff@example.com")
    _register(client, "other@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)
    invite = client.post(
        f"/api/v1/workspaces/{ws['id']}/invites",
        headers=owner, json={"email": "staff@example.com", "role": "member"},
    ).json()

    # 다른 워크스페이스 owner는 취소 불가
    other_ws = _make_ws(client, _auth(client, "other@example.com"), name="다른WS")
    assert other_ws
    resp = client.delete(f"/api/v1/invites/{invite['id']}", headers=_auth(client, "other@example.com"))
    assert resp.status_code == 403

    # owner 취소 → status=revoked, 이후 수락 불가
    assert client.delete(f"/api/v1/invites/{invite['id']}", headers=owner).status_code == 204
    resp = client.post(
        f"/api/v1/invites/{invite['token']}/accept", headers=_auth(client, "staff@example.com")
    )
    assert resp.status_code == 410


def test_invite_only_owner_can_create(client):
    _register(client, "owner@example.com")
    _register(client, "admin@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)
    _invite_accept(client, owner, ws["id"], "admin@example.com", role="admin")
    resp = client.post(
        f"/api/v1/workspaces/{ws['id']}/invites",
        headers=_auth(client, "admin@example.com"),
        json={"email": "x@example.com", "role": "member"},
    )
    assert resp.status_code == 403


# ── 모듈 설정 ─────────────────────────────────────────────

def test_modules_list_by_type(client):
    _register(client, "p@example.com", workspace_type="PERSONAL")
    headers = _auth(client, "p@example.com")
    ws_id = client.get("/api/v1/auth/me", headers=headers).json()["workspaces"][0]["id"]
    mods = client.get(f"/api/v1/workspaces/{ws_id}/modules", headers=headers).json()
    codes = {m["module_code"] for m in mods}
    assert {"accounts", "transactions", "schedules", "todos", "ai_assistant"} <= codes
    assert "sales" not in codes
    assert all(m["enabled"] for m in mods)


def test_module_toggle_owner_only(client):
    _register(client, "owner@example.com")
    _register(client, "v@example.com")
    owner = _auth(client, "owner@example.com")
    ws = _make_ws(client, owner)
    _invite_accept(client, owner, ws["id"], "v@example.com", role="viewer")

    resp = client.put(
        f"/api/v1/workspaces/{ws['id']}/modules/sales",
        headers=_auth(client, "v@example.com"), json={"enabled": False},
    )
    assert resp.status_code == 403

    resp = client.put(
        f"/api/v1/workspaces/{ws['id']}/modules/sales",
        headers=owner, json={"enabled": False, "config": {"a": 1}},
    )
    assert resp.status_code == 200 and resp.json()["enabled"] is False
    mods = client.get(f"/api/v1/workspaces/{ws['id']}/modules", headers=owner).json()
    assert next(m for m in mods if m["module_code"] == "sales")["enabled"] is False


def test_module_wrong_type_422(client):
    _register(client, "p@example.com", workspace_type="PERSONAL")
    headers = _auth(client, "p@example.com")
    ws_id = client.get("/api/v1/auth/me", headers=headers).json()["workspaces"][0]["id"]
    resp = client.put(
        f"/api/v1/workspaces/{ws_id}/modules/sales", headers=headers, json={"enabled": True}
    )
    assert resp.status_code == 422
    resp = client.put(
        f"/api/v1/workspaces/{ws_id}/modules/nonexistent", headers=headers, json={"enabled": True}
    )
    assert resp.status_code == 422
