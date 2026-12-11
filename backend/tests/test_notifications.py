# -*- coding: utf-8 -*-
"""내부 알림 API 테스트 — 자동 생성·중복 방지·워크스페이스/사용자 권한 격리 검증."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from app.db.session import get_db
from app.db.models.b2c.schedule import PersonalTodo, TodoStatus
from app.main import app


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client, email, ws_type):
    resp = client.post("/api/v1/auth/register", json={
        "email": email, "password": "password123", "display_name": "사용자", "workspace_type": ws_type,
    })
    assert resp.status_code == 201, resp.text
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"}).json()["access_token"]
    ws = resp.json()["workspaces"][0]["id"]
    return {"ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(ws)}}


def _add_todo(db_session, ws, title, due):
    todo = PersonalTodo(workspace_id=ws, title=title, due_date=due, status=TodoStatus.PENDING.value)
    db_session.add(todo)
    db_session.commit()
    return todo.id


def test_overdue_todo_generates_notification_once(client, db_session):
    ctx = _register(client, "noti-a@example.com", "PERSONAL")
    _add_todo(db_session, ctx["ws"], "기한 지난 작업", date.today() - timedelta(days=1))
    first = client.get("/api/v1/notifications", headers=ctx["h"])
    assert first.status_code == 200, first.text
    items1 = first.json()["items"]
    assert any(n["type"] == "todo_overdue" and n["source_type"] == "personal_todo" for n in items1)
    count1 = len(items1)
    # 두 번째 조회 — 중복 생성 없이 동일 건수 유지
    second = client.get("/api/v1/notifications", headers=ctx["h"])
    assert len(second.json()["items"]) == count1
    assert first.json()["unread_count"] >= 1


def test_notification_isolated_between_workspaces(client, db_session):
    a = _register(client, "noti-b@example.com", "PERSONAL")
    b = _register(client, "noti-c@example.com", "PERSONAL")
    _add_todo(db_session, a["ws"], "A의 기한 지난 작업", date.today() - timedelta(days=1))
    items_a = client.get("/api/v1/notifications", headers=a["h"]).json()["items"]
    assert len(items_a) >= 1
    noti_id = items_a[0]["id"]
    # 다른 워크스페이스 사용자 목록에는 없음
    items_b = client.get("/api/v1/notifications", headers=b["h"]).json()["items"]
    assert all(n["id"] != noti_id for n in items_b)
    # 다른 사용자가 읽음 처리 시도 → 404(존재 자체 비노출)
    resp = client.post(f"/api/v1/notifications/{noti_id}/read", headers=b["h"])
    assert resp.status_code == 404


def test_mark_read_and_read_all(client, db_session):
    ctx = _register(client, "noti-d@example.com", "PERSONAL")
    _add_todo(db_session, ctx["ws"], "읽음 처리 대상", date.today())
    items = client.get("/api/v1/notifications", headers=ctx["h"]).json()["items"]
    assert len(items) >= 1
    nid = items[0]["id"]
    resp = client.post(f"/api/v1/notifications/{nid}/read", headers=ctx["h"])
    assert resp.status_code == 200, resp.text
    assert resp.json()["read_at"] is not None
    # read-all 후 unread_count 0
    client.post("/api/v1/notifications/read-all", headers=ctx["h"])
    after = client.get("/api/v1/notifications", headers=ctx["h"]).json()
    assert after["unread_count"] == 0


def test_completed_todo_generates_no_notification(client, db_session):
    ctx = _register(client, "noti-e@example.com", "PERSONAL")
    todo = PersonalTodo(workspace_id=ctx["ws"], title="완료된 작업",
                        due_date=date.today() - timedelta(days=2), status=TodoStatus.DONE.value)
    db_session.add(todo)
    db_session.commit()
    items = client.get("/api/v1/notifications", headers=ctx["h"]).json()["items"]
    assert all(n["source_id"] != todo.id for n in items)
