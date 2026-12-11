"""인증 API 테스트 — 회원가입/로그인/토큰/로그아웃/비밀번호 변경.

get_db를 임시 SQLite 세션으로 오버라이드하여 dev.db와 분리한다.
"""
import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.db.models.core import Membership, User, Workspace
from app.main import app


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client, email="user@example.com", password="password123", **kw):
    return client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": password, "display_name": "테스트", **kw},
    )


def _login(client, email="user@example.com", password="password123"):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_register_success(client, db_session):
    resp = _register(client)
    assert resp.status_code == 201
    data = resp.json()
    assert data["email"] == "user@example.com"
    # 기본 워크스페이스 + owner 멤버십 자동 생성
    assert len(data["workspaces"]) == 1
    ws = data["workspaces"][0]
    assert ws["type"] == "PERSONAL" and ws["role"] == "owner"

    user = db_session.query(User).filter_by(email="user@example.com").one()
    assert db_session.query(Workspace).filter_by(owner_id=user.id).count() == 1
    assert db_session.query(Membership).filter_by(user_id=user.id).count() == 1
    # 평문 비밀번호가 저장되지 않음
    assert user.password_hash != "password123"


def test_register_workspace_type(client):
    resp = _register(client, workspace_type="COMPANY", workspace_name="주식회사 테스트")
    assert resp.status_code == 201
    ws = resp.json()["workspaces"][0]
    assert ws["type"] == "COMPANY" and ws["name"] == "주식회사 테스트"


def test_register_duplicate_email_409(client):
    _register(client)
    resp = _register(client)
    assert resp.status_code == 409
    assert resp.json()["code"] == "AUTH_CONFLICT"


def test_register_short_password_422(client):
    resp = _register(client, password="short")
    assert resp.status_code == 422


def test_login_success(client):
    _register(client)
    resp = _login(client)
    assert resp.status_code == 200
    data = resp.json()
    assert data["access_token"] and data["refresh_token"]
    assert data["token_type"] == "bearer"


def test_login_wrong_password(client):
    _register(client)
    resp = _login(client, password="wrong-pass")
    assert resp.status_code == 401
    assert resp.json()["code"] == "AUTH_CREDENTIALS_INVALID"


def test_login_unknown_user(client):
    resp = _login(client, email="noone@example.com")
    assert resp.status_code == 401


def test_me_with_token(client):
    _register(client)
    token = _login(client).json()["access_token"]
    resp = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    assert resp.json()["email"] == "user@example.com"


def test_me_without_token_401(client):
    assert client.get("/api/v1/auth/me").status_code == 401


def test_me_bad_token_401(client):
    resp = client.get("/api/v1/auth/me", headers={"Authorization": "Bearer bad.token.here"})
    assert resp.status_code == 401


def test_refresh_issues_new_tokens(client):
    _register(client)
    tokens = _login(client).json()
    resp = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 200
    assert resp.json()["access_token"]


def test_refresh_with_access_token_rejected(client):
    _register(client)
    tokens = _login(client).json()
    resp = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["access_token"]})
    assert resp.status_code == 401


def test_logout_revokes_tokens(client):
    _register(client)
    tokens = _login(client).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    # 기존 access/refresh 모두 폐기됨
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    resp = client.post("/api/v1/auth/refresh", json={"refresh_token": tokens["refresh_token"]})
    assert resp.status_code == 401


def test_password_change_revokes_old_tokens(client):
    _register(client)
    tokens = _login(client).json()
    headers = {"Authorization": f"Bearer {tokens['access_token']}"}
    resp = client.post(
        "/api/v1/auth/password",
        headers=headers,
        json={"current_password": "password123", "new_password": "new-password99"},
    )
    assert resp.status_code == 204
    # 기존 토큰 폐기, 새 비밀번호로 재로그인 가능
    assert client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert _login(client, password="new-password99").status_code == 200
    assert _login(client, password="password123").status_code == 401


def test_password_change_wrong_current(client):
    _register(client)
    tokens = _login(client).json()
    resp = client.post(
        "/api/v1/auth/password",
        headers={"Authorization": f"Bearer {tokens['access_token']}"},
        json={"current_password": "nope", "new_password": "new-password99"},
    )
    assert resp.status_code == 401
