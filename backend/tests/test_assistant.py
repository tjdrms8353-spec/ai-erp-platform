"""AI 업무 비서 API/조회 도구 테스트(5단계-1/2).

검증: 대화 소유자 격리, 메시지 역할 제한, 페이지네이션, 모듈/워크스페이스 유형 제한,
SQL·임의 함수 입력 차단, read-only 도구 실행 이력, B2B/B2C 대표 조회 결과.
"""
from datetime import date
from decimal import Decimal
import threading
import time

import pytest
from fastapi.testclient import TestClient

from app.db.models.b2b import Customer, Sale
from app.db.models.b2c import PersonalAccount, PersonalDocument, PersonalTransaction
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client, email, ws_type="COMPANY"):
    resp = client.post("/api/v1/auth/register", json={
        "email": email, "password": "password123", "display_name": "사용자", "workspace_type": ws_type,
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


def _auth(client, email):
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    assert resp.status_code == 200, resp.text
    return resp.json()["access_token"]


def _h(token, ws_id):
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(ws_id)}


@pytest.fixture()
def biz(client):
    data = _register(client, "owner@example.com", "COMPANY")
    token = _auth(client, "owner@example.com")
    ws = data["workspaces"][0]["id"]
    return {"token": token, "ws": ws, "h": _h(token, ws)}


@pytest.fixture()
def personal(client):
    data = _register(client, "me@example.com", "PERSONAL")
    token = _auth(client, "me@example.com")
    ws = data["workspaces"][0]["id"]
    return {"token": token, "ws": ws, "h": _h(token, ws)}


def _execute(client, h, tool_code, payload=None, **kw):
    return client.post("/api/v1/assistant/tools/execute", headers=h, json={
        "tool_code": tool_code, "input": payload or {}, **kw,
    })


def _invite_member(client, owner_h, ws_id, email, role="viewer"):
    _register(client, email, "PERSONAL")
    token = _auth(client, email)
    inv = client.post(f"/api/v1/workspaces/{ws_id}/invites", headers=owner_h,
                      json={"email": email, "role": role})
    assert inv.status_code in (200, 201), inv.text
    accept = client.post(f"/api/v1/invites/{inv.json()['token']}/accept",
                         headers={"Authorization": f"Bearer {token}"})
    assert accept.status_code == 200, accept.text
    return token


def test_tools_list_workspace_type_separation(client, biz, personal):
    btools = client.get("/api/v1/assistant/tools", headers=biz["h"])
    assert btools.status_code == 200, btools.text
    bcodes = {t["code"] for t in btools.json()}
    assert "b2b_sales_overview" in bcodes and "b2c_finance_summary" not in bcodes
    assert all(t["input_schema"] and t["output_schema"] for t in btools.json())

    ptools = client.get("/api/v1/assistant/tools", headers=personal["h"])
    pcodes = {t["code"] for t in ptools.json()}
    assert "b2c_finance_summary" in pcodes and "b2b_sales_overview" not in pcodes

    forbidden = _execute(client, personal["h"], "b2b_sales_overview")
    assert forbidden.status_code == 403
    assert forbidden.json()["code"] == "TOOL_FORBIDDEN"


def test_workspace_header_required_and_unknown_tool(client, biz):
    no_ws = client.get("/api/v1/assistant/tools", headers={"Authorization": biz["h"]["Authorization"]})
    assert no_ws.status_code == 422
    unknown = _execute(client, biz["h"], "raw_sql_or_python")
    assert unknown.status_code == 404
    assert unknown.json()["code"] == "TOOL_NOT_FOUND"


def test_forbidden_tool_input_and_failed_audit(client, biz):
    resp = _execute(client, biz["h"], "b2b_sales_overview", {"sql": "select * from sales"})
    assert resp.status_code == 422
    assert resp.json()["code"] == "TOOL_INPUT_FORBIDDEN"

    runs = client.get("/api/v1/assistant/tool-runs", headers=biz["h"])
    assert runs.status_code == 200
    assert runs.json()["total"] >= 1
    assert runs.json()["items"][0]["status"] == "failed"
    assert runs.json()["items"][0]["error_code"] == "TOOL_INPUT_FORBIDDEN"


def test_b2b_sales_overview_workspace_isolation(client, biz, db_session):
    other = _register(client, "other@example.com", "COMPANY")
    other_ws = other["workspaces"][0]["id"]

    def seed_sale(ws_id, doc_no, customer_name, amount):
        customer = Customer(workspace_id=ws_id, name=customer_name, type="corp", relation="customer", is_active=True)
        db_session.add(customer)
        db_session.flush()
        sale = Sale(workspace_id=ws_id, customer_id=customer.id, doc_no=doc_no,
                    issue_date=date(2026, 12, 1), status="issued", supply_amount=Decimal(amount),
                    tax_amount=Decimal("0"), total_amount=Decimal(amount), paid_amount=Decimal("0"),
                    receivable_amount=Decimal(amount))
        db_session.add(sale)

    seed_sale(biz["ws"], "S-1", "우리거래처", "100000")
    seed_sale(other_ws, "S-9", "다른회사거래처", "999000")
    db_session.commit()

    resp = _execute(client, biz["h"], "b2b_sales_overview", {"from_date": "2026-12-01", "to_date": "2026-12-31"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    result = body["result"]
    assert result["tool_code"] == "b2b_sales_overview"
    assert result["currency"] == "KRW"
    assert result["period"] == {"from_date": "2026-12-01", "to_date": "2026-12-31"}
    assert result["data"]["confirmed_sales"]["total_amount"] == 100000.0
    assert result["total_count"] == 1
    names = [x["customer_name"] for x in result["data"]["by_customer"]]
    assert names == ["우리거래처"]
    assert body["run"]["status"] == "completed"

    # read-only 실행 후 업무 데이터는 변경되지 않는다
    assert db_session.query(Sale).filter_by(workspace_id=biz["ws"]).count() == 1


def test_module_disabled_blocks_tool(client, biz):
    resp = client.put(f"/api/v1/workspaces/{biz['ws']}/modules/sales", headers={
        "Authorization": biz["h"]["Authorization"]
    }, json={"enabled": False})
    assert resp.status_code in (200, 204), resp.text
    listed = client.get("/api/v1/assistant/tools", headers=biz["h"]).json()
    assert "b2b_sales_overview" not in {t["code"] for t in listed}
    blocked = _execute(client, biz["h"], "b2b_sales_overview")
    assert blocked.status_code == 403
    assert blocked.json()["code"] == "MODULE_DISABLED"


def test_input_validation_limits(client, biz):
    bad_range = _execute(client, biz["h"], "b2b_sales_overview", {"from_date": "2026-12-10", "to_date": "2026-12-01"})
    assert bad_range.status_code == 422
    too_long = _execute(client, biz["h"], "b2b_sales_overview", {"from_date": "2025-01-01", "to_date": "2026-12-31"})
    assert too_long.status_code == 422
    bad_limit = _execute(client, biz["h"], "b2b_sales_overview", {"limit": 101})
    assert bad_limit.status_code == 422


def test_b2c_finance_summary_and_document_metadata(client, personal, db_session):
    acc = PersonalAccount(workspace_id=personal["ws"], name="급여통장", type="bank",
                          initial_balance=Decimal("0"), balance=Decimal("1900000"), is_active=True)
    db_session.add(acc)
    db_session.flush()
    db_session.add_all([
        PersonalTransaction(workspace_id=personal["ws"], account_id=acc.id, txn_date=date(2026, 12, 1),
                            type="income", amount=Decimal("2000000")),
        PersonalTransaction(workspace_id=personal["ws"], account_id=acc.id, txn_date=date(2026, 12, 2),
                            type="expense", amount=Decimal("100000")),
        PersonalDocument(workspace_id=personal["ws"], title="여권 사본", doc_category="신분증",
                         doc_date=date(2026, 1, 1), tags=["중요"], description="메타데이터만"),
    ])
    db_session.commit()

    resp = _execute(client, personal["h"], "b2c_finance_summary", {"from_date": "2026-12-01", "to_date": "2026-12-31"})
    assert resp.status_code == 200, resp.text
    data = resp.json()["result"]["data"]
    assert data["income_total"] == 2000000.0
    assert data["expense_total"] == 100000.0
    assert data["net_income"] == 1900000.0
    assert "현재 총자산이 아님" in data["net_income_note"]

    docs = _execute(client, personal["h"], "b2c_document_search", {"query": "여권"})
    assert docs.status_code == 200
    item = docs.json()["result"]["data"]["documents"][0]
    assert item["title"] == "여권 사본"
    assert "ocr_text" not in item and "content" not in item and "file_path" not in item


def test_conversation_crud_message_role_archive_and_pagination(client, biz):
    created = client.post("/api/v1/assistant/conversations", headers=biz["h"], json={"title": "업무 질의"})
    assert created.status_code == 201, created.text
    conv_id = created.json()["id"]
    assert created.json()["status"] == "active"

    for text in ["첫 질문", "두번째 질문"]:
        resp = client.post(f"/api/v1/assistant/conversations/{conv_id}/messages", headers=biz["h"],
                           json={"content": text, "role": "system"})
        assert resp.status_code == 201, resp.text
        assert resp.json()["role"] == "user"  # 사용자는 system/tool 역할을 만들 수 없다

    msgs = client.get(f"/api/v1/assistant/conversations/{conv_id}/messages", headers=biz["h"], params={"page": 1, "size": 1})
    assert msgs.status_code == 200
    assert msgs.json()["total"] == 2 and len(msgs.json()["items"]) == 1

    archived = client.post(f"/api/v1/assistant/conversations/{conv_id}/archive", headers=biz["h"])
    assert archived.status_code == 200 and archived.json()["status"] == "archived"
    blocked = client.post(f"/api/v1/assistant/conversations/{conv_id}/messages", headers=biz["h"], json={"content": "추가"})
    assert blocked.status_code == 422


def test_conversation_owner_isolation_even_in_company_workspace(client, biz):
    created = client.post("/api/v1/assistant/conversations", headers=biz["h"], json={"title": "비공개 대화"})
    conv_id = created.json()["id"]
    viewer_token = _invite_member(client, {"Authorization": biz["h"]["Authorization"]}, biz["ws"], "viewer@example.com", "viewer")
    viewer_h = _h(viewer_token, biz["ws"])

    # viewer는 AI 비서 조회 도구를 사용할 수 있지만 다른 사용자의 대화는 볼 수 없다
    tools = client.get("/api/v1/assistant/tools", headers=viewer_h)
    assert tools.status_code == 200
    resp = client.get(f"/api/v1/assistant/conversations/{conv_id}", headers=viewer_h)
    assert resp.status_code == 403
    listed = client.get("/api/v1/assistant/conversations", headers=viewer_h).json()
    assert listed["total"] == 0


def test_tool_run_conversation_reference_validation(client, biz):
    mine = client.post("/api/v1/assistant/conversations", headers=biz["h"], json={"title": "내 대화"}).json()
    viewer_token = _invite_member(client, {"Authorization": biz["h"]["Authorization"]}, biz["ws"], "v2@example.com", "viewer")
    viewer_h = _h(viewer_token, biz["ws"])

    # 다른 사용자 소유 대화 id를 도구 실행 이력에 연결할 수 없다
    resp = _execute(client, viewer_h, "common_workspace_context", {}, conversation_id=mine["id"])
    assert resp.status_code == 403

    ok = _execute(client, biz["h"], "common_workspace_context", {}, conversation_id=mine["id"])
    assert ok.status_code == 200, ok.text
    assert ok.json()["run"]["conversation_id"] == mine["id"]


def test_provider_status_is_readonly_metadata(client, biz):
    resp = client.get("/api/v1/assistant/provider/status", headers=biz["h"])
    assert resp.status_code == 200, resp.text
    data = resp.json()
    assert data["prompt_version"] == "apv1"
    assert data["provider"] in ("rules", "ollama")
    assert data["max_message_chars"] == 4000
    assert data["max_context_messages"] <= 20
    assert data["max_concurrent_jobs"] >= 1
    assert data["active_inferences"] >= 0
    assert data["waiting_inferences"] >= 0


def test_llm_resource_manager_serializes_inference_slots():
    """동시성 상한 1 기준으로 두 번째 추론은 첫 slot 해제 후에만 시작된다."""
    from app.services.llm.resources import LLMResourceManager

    manager = LLMResourceManager()
    entered_second = threading.Event()
    errors = []

    def second_inference():
        try:
            with manager.inference_slot(wait_timeout_seconds=2):
                entered_second.set()
        except Exception as exc:  # pragma: no cover - 실패 시 아래 assert에서 원인 표시
            errors.append(exc)

    with manager.inference_slot(wait_timeout_seconds=1):
        thread = threading.Thread(target=second_inference)
        thread.start()
        time.sleep(0.1)
        snapshot = manager.snapshot()
        assert snapshot.active_inferences == 1
        assert snapshot.waiting_inferences == 1
        assert not entered_second.is_set()

    thread.join(timeout=3)
    assert not errors
    assert entered_second.is_set()
    snapshot = manager.snapshot()
    assert snapshot.active_inferences == 0
    assert snapshot.waiting_inferences == 0
