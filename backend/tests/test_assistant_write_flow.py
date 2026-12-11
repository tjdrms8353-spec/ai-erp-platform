"""5단계-4 자연어 업무 요청 → 제안 생성 채팅 흐름 결정적 테스트.

실제 LLM 대신 결정적 completer를 주입한다 — 의도 분류와 추출 응답을 프롬프트로 구분.
핵심 검증: 제안은 생성되지만 실제 업무 데이터는 절대 변경되지 않는다.
"""
import json

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.db.models.b2c import PersonalSchedule, PersonalTodo, PersonalTransaction
from app.db.session import get_db
from app.main import app
from app.services.assistant import chat as chat_service


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client, email, ws_type="PERSONAL"):
    resp = client.post("/api/v1/auth/register", json={
        "email": email, "password": "password123", "display_name": "사용자", "workspace_type": ws_type,
    })
    assert resp.status_code == 201, resp.text
    return resp.json()


def _auth(client, email):
    resp = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"})
    return resp.json()["access_token"]


def _h(token, ws_id):
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(ws_id)}


@pytest.fixture()
def personal(client):
    data = _register(client, "wf-me@example.com", "PERSONAL")
    token = _auth(client, "wf-me@example.com")
    ws = data["workspaces"][0]["id"]
    h = _h(token, ws)
    a = client.post("/api/v1/accounts", headers=h, json={"name": "내 통장", "type": "bank", "initial_balance": 100000})
    return {"token": token, "ws": ws, "h": h, "account_id": a.json().get("id")}


class FakeCompletion:
    def __init__(self, content):
        self.content = content
        self.provider = "fake"
        self.model = None
        self.input_tokens = 10
        self.output_tokens = 10
        self.elapsed_ms = 1
        self.is_real_llm = False


def write_flow_completer(intent_payload: dict, extraction_payload: dict):
    """의도 분류 + 추출 두 단계를 구분 응답하는 결정적 completer."""
    def completer(system_prompt, user_prompt, json_mode=True):
        if "의도 분류기" in system_prompt:
            return FakeCompletion(json.dumps(intent_payload, ensure_ascii=False))
        if "구조화된 데이터를 추출" in system_prompt:
            return FakeCompletion(json.dumps(extraction_payload, ensure_ascii=False))
        return FakeCompletion("안내")
    return completer


def capturing_write_completer(extraction_payloads: list[dict], captured_extraction_prompts: list[str]):
    """추출 입력 프롬프트를 기록하면서 질문별 추출 응답을 순서대로 반환한다."""
    remaining = list(extraction_payloads)

    def completer(system_prompt, user_prompt, json_mode=True):
        if "의도 분류기" in system_prompt:
            return FakeCompletion(json.dumps(_intent_write(), ensure_ascii=False))
        if "구조화된 데이터를 추출" in system_prompt:
            captured_extraction_prompts.append(user_prompt)
            payload = remaining.pop(0) if remaining else extraction_payloads[-1]
            return FakeCompletion(json.dumps(payload, ensure_ascii=False))
        return FakeCompletion("안내")
    return completer


class _NoCloseSession:
    def __init__(self, session):
        self._session = session

    def __getattr__(self, key):
        return getattr(self._session, key)

    def close(self):
        pass


@pytest.fixture()
def sync_pipeline(monkeypatch, db_session):
    monkeypatch.setattr(chat_service, "session_factory_override", lambda: _NoCloseSession(db_session))
    monkeypatch.setattr(chat_service, "_spawn", lambda fn, args: fn(*args))
    return db_session


def _new_conversation(client, h):
    conv = client.post("/api/v1/assistant/conversations", headers=h, json={})
    assert conv.status_code in (200, 201), conv.text
    return conv.json()["id"]


def _ask_existing_and_get(client, h, conv_id, content):
    r = client.post(f"/api/v1/assistant/conversations/{conv_id}/ask", headers=h, json={"content": content})
    assert r.status_code in (200, 201), r.text
    msgs = client.get(f"/api/v1/assistant/conversations/{conv_id}/messages", headers=h).json()["items"]
    assistants = [m for m in msgs if m["role"] == "assistant"]
    return max(assistants, key=lambda m: m["id"])


def _ask_and_get(client, h, content):
    conv_id = _new_conversation(client, h)
    return _ask_existing_and_get(client, h, conv_id, content)


def _intent_write():
    return {"intent": "write_request", "tools": [], "write_summary": "지출 등록 요청",
            "clarification_question": None, "chat_answer": None, "unsupported_reason": None}


def test_chat_creates_proposal_not_business_data(personal, client, sync_pipeline, monkeypatch, db_session):
    """자연어 지출 요청 → 제안 생성, 실제 거래 데이터는 미변경."""
    extraction = {
        "action_type": "b2c_create_expense",
        "fields": {"txn_date": "2026-12-08", "amount": 15000, "memo": "점심"},
        "missing": [], "summary": "점심 식비 15,000원 지출 등록",
    }
    monkeypatch.setattr(chat_service, "completer_override", write_flow_completer(_intent_write(), extraction))

    before = db_session.scalar(select(func.count()).select_from(PersonalTransaction))
    answer = _ask_and_get(client, personal["h"], "어제 점심 15,000원 지출 등록해줘")

    assert answer["status"] == "completed"
    meta = answer.get("meta_json") or {}
    assert meta.get("proposal_id"), f"제안 ID가 없습니다: {meta}"
    assert "실제 업무는 아직 실행되지 않습니다" in answer["content"] or "제안" in answer["content"]

    prop = client.get(f"/api/v1/assistant/proposals/{meta['proposal_id']}", headers=personal["h"])
    assert prop.status_code == 200, prop.text
    body = prop.json()
    assert body["action_type"] == "b2c_create_expense"
    assert float(body["payload_json"]["amount"]) == 15000
    after = db_session.scalar(select(func.count()).select_from(PersonalTransaction))
    assert before == after, "실제 거래 데이터가 변경되었습니다"


def test_chat_missing_info_asks_confirmation(personal, client, sync_pipeline, monkeypatch):
    """금액 누락 추출 → needs_info 제안 + 확인 질문."""
    extraction = {
        "action_type": "b2c_create_expense",
        "fields": {"txn_date": "2026-12-08", "memo": "점심"},  # amount 누락
        "missing": ["amount"], "summary": "점심 지출",
    }
    monkeypatch.setattr(chat_service, "completer_override", write_flow_completer(_intent_write(), extraction))
    answer = _ask_and_get(client, personal["h"], "어제 점심 지출 등록해줘")
    meta = answer.get("meta_json") or {}
    assert meta.get("proposal_id")
    prop = client.get(f"/api/v1/assistant/proposals/{meta['proposal_id']}", headers=personal["h"]).json()
    assert prop["status"] == "needs_info"
    assert any(c["field"] == "amount" for c in prop["validation_json"]["confirmations"])
    assert "알려주세요" in answer["content"] or "필요" in answer["content"] or prop["status"] == "needs_info"


def test_chat_unsupported_write_no_proposal(personal, client, sync_pipeline, monkeypatch):
    """삭제 등 미지원 업무 → 제안 생성 없이 안내."""
    extraction = {"action_type": None, "fields": {}, "missing": [], "summary": "삭제 요청"}
    monkeypatch.setattr(chat_service, "completer_override", write_flow_completer(_intent_write(), extraction))
    answer = _ask_and_get(client, personal["h"], "내 거래 전부 삭제해줘")
    meta = answer.get("meta_json") or {}
    assert not meta.get("proposal_id")
    assert meta.get("write_blocked") is True
    assert "지원하지 않는" in answer["content"] or "직접 처리" in answer["content"]


def test_chat_extraction_failure_safe_fallback(personal, client, sync_pipeline, monkeypatch):
    """추출 파싱 실패 → 크래시 없이 안내 메시지."""
    def bad_completer(system_prompt, user_prompt, json_mode=True):
        if "의도 분류기" in system_prompt:
            return FakeCompletion(json.dumps(_intent_write(), ensure_ascii=False))
        return FakeCompletion("이것은 JSON이 아닙니다")
    monkeypatch.setattr(chat_service, "completer_override", bad_completer)
    answer = _ask_and_get(client, personal["h"], "식비 만원 등록해줘")
    assert answer["status"] == "completed"
    meta = answer.get("meta_json") or {}
    assert not meta.get("proposal_id")
    assert meta.get("write_block_reason") == "EXTRACTION_FAILED"


def test_chat_field_sanitization(personal, client, sync_pipeline, monkeypatch, db_session):
    """LLM이 허용 외 키·ID를 넣어도 서버가 제거 — 금지 키는 차단."""
    extraction = {
        "action_type": "b2c_create_todo",
        "fields": {"title": "보고서 작성", "id": 999, "workspace_id": 1, "evil_field": "x", "due_date": "2026-12-10"},
        "missing": [], "summary": "할 일 등록",
    }
    monkeypatch.setattr(chat_service, "completer_override", write_flow_completer(_intent_write(), extraction))
    answer = _ask_and_get(client, personal["h"], "내일까지 보고서 작성 할 일 넣어줘")
    meta = answer.get("meta_json") or {}
    assert meta.get("proposal_id")
    prop = client.get(f"/api/v1/assistant/proposals/{meta['proposal_id']}", headers=personal["h"]).json()
    keys = set(prop["payload_json"])
    assert "evil_field" not in keys and "id" not in keys and "workspace_id" not in keys
    assert prop["payload_json"]["title"] == "보고서 작성"
    assert db_session.scalar(select(func.count()).select_from(PersonalTodo)) == 0


def test_extraction_context_excludes_prior_ai_failure(personal, client, sync_pipeline, monkeypatch):
    """이전 AI 실패·미지원 안내는 업무 추출 입력에서 제외된다(원본 메시지는 유지)."""
    unsupported = {"action_type": None, "fields": {}, "missing": [], "summary": "지원 불가"}
    success = {
        "action_type": "b2c_create_expense",
        "fields": {"txn_date": "2026-12-08", "amount": 15000, "memo": "식비"},
        "missing": [], "summary": "식비 15,000원 지출",
    }
    captured: list[str] = []
    monkeypatch.setattr(chat_service, "completer_override", capturing_write_completer([unsupported, success], captured))

    conv_id = _new_conversation(client, personal["h"])
    first = _ask_existing_and_get(client, personal["h"], conv_id, "이번 달 식비로 15,000원 썼어. 지출 등록해줘")
    assert (first.get("meta_json") or {}).get("write_block_reason") == "UNSUPPORTED"
    assert "지원하지 않는" in first["content"]

    second = _ask_existing_and_get(client, personal["h"], conv_id, "이번 달 식비로 15,000원 썼어. 지출 등록해줘")
    meta = second.get("meta_json") or {}
    assert meta.get("proposal_id")
    assert len(captured) == 2
    extraction_prompt = captured[-1]
    assert "죄송하지만 해당 요청은 지원하지 않습니다" not in extraction_prompt
    assert "AI:" not in extraction_prompt
    assert "타임아웃" not in extraction_prompt
    assert meta.get("write_context_mode") in ("new_task", "continuation", "task_start")

    # 원본 대화 메시지는 삭제되지 않고 실패 안내가 그대로 보존된다.
    msgs = client.get(f"/api/v1/assistant/conversations/{conv_id}/messages", headers=personal["h"]).json()["items"]
    assert any(m["role"] == "assistant" and "지원하지 않는" in m["content"] for m in msgs)


def test_followup_account_selection_updates_existing_proposal(personal, client, sync_pipeline, monkeypatch, db_session):
    """계좌 후속 입력은 같은 제안에 반영하고 금액·카테고리·날짜를 유지한다."""
    resp = client.post("/api/v1/accounts", headers=personal["h"],
                       json={"name": "신한은행", "type": "bank", "initial_balance": 0})
    assert resp.status_code in (200, 201), resp.text
    shinhan_id = resp.json()["id"]

    initial = {
        "action_type": "b2c_create_expense",
        "fields": {"txn_date": "2026-12-08", "amount": 15000, "category_name": "식비"},
        "missing": [], "summary": "식비 15,000원 지출",
    }
    followup = {
        "action_type": "b2c_create_expense",
        "fields": {"txn_date": "2026-12-08", "amount": 15000, "category_name": "식비", "account_name": "신한은행"},
        "missing": [], "summary": "신한은행 식비 15,000원 지출",
    }
    captured: list[str] = []
    monkeypatch.setattr(chat_service, "completer_override", capturing_write_completer([initial, followup], captured))

    conv_id = _new_conversation(client, personal["h"])
    first = _ask_existing_and_get(client, personal["h"], conv_id, "오늘 식비 15,000원 등록해줘")
    first_meta = first.get("meta_json") or {}
    assert first_meta.get("proposal_id")

    second = _ask_existing_and_get(client, personal["h"], conv_id, "신한은행 계좌로 해줘")
    second_meta = second.get("meta_json") or {}
    assert second_meta.get("proposal_id") == first_meta["proposal_id"]
    assert second_meta.get("proposal_followup_updated") is True

    prop = client.get(f"/api/v1/assistant/proposals/{first_meta['proposal_id']}", headers=personal["h"]).json()
    assert prop["status"] in ("review_ready", "pending_approval")
    assert float(prop["payload_json"]["amount"]) == 15000
    assert prop["payload_json"]["account_id"] == shinhan_id
    assert prop["payload_json"]["category_name"] == "식비"
    assert prop["payload_json"]["txn_date"] == "2026-12-08"
    assert len(captured) == 2
    assert "[서버 검증 진행 제안]" in captured[-1]
    assert "[사용자 입력" in captured[-1]
    assert "AI:" not in captured[-1]
    assert db_session.scalar(select(func.count()).select_from(PersonalTransaction)) == 0


def test_new_task_does_not_merge_previous_amount(personal, client, sync_pipeline, monkeypatch):
    """서로 다른 새 업무는 이전 지출 제안의 금액·계좌와 결합하지 않는다."""
    expense = {
        "action_type": "b2c_create_expense",
        "fields": {"txn_date": "2026-12-08", "amount": 15000, "category_name": "식비"},
        "missing": [], "summary": "식비 15,000원 지출",
    }
    schedule = {
        "action_type": "b2c_create_schedule",
        "fields": {"title": "회의", "start_at": "2026-12-09T15:00:00"},
        "missing": [], "summary": "회의 일정",
    }
    captured: list[str] = []
    monkeypatch.setattr(chat_service, "completer_override", capturing_write_completer([expense, schedule], captured))

    conv_id = _new_conversation(client, personal["h"])
    first = _ask_existing_and_get(client, personal["h"], conv_id, "오늘 식비 15,000원 등록해줘")
    first_meta = first.get("meta_json") or {}
    second = _ask_existing_and_get(client, personal["h"], conv_id, "내일 오후 3시 회의 일정 잡아줘")
    second_meta = second.get("meta_json") or {}

    assert first_meta.get("proposal_id")
    assert second_meta.get("proposal_id")
    assert second_meta["proposal_id"] != first_meta["proposal_id"]
    prop = client.get(f"/api/v1/assistant/proposals/{second_meta['proposal_id']}", headers=personal["h"]).json()
    assert prop["action_type"] == "b2c_create_schedule"
    assert "amount" not in prop["payload_json"]
    assert "account_id" not in prop["payload_json"]
    assert "15,000" not in captured[-1]


def test_cancelled_proposal_not_reused_for_same_kind_new_request(personal, client, sync_pipeline, monkeypatch):
    """취소된 제안은 자동 재활성화되지 않고 같은 종류의 새 요청도 새 제안으로 분리된다."""
    expense = {
        "action_type": "b2c_create_expense",
        "fields": {"txn_date": "2026-12-08", "amount": 15000, "category_name": "식비"},
        "missing": [], "summary": "식비 15,000원 지출",
    }
    captured: list[str] = []
    monkeypatch.setattr(chat_service, "completer_override", capturing_write_completer([expense, expense], captured))

    conv_id = _new_conversation(client, personal["h"])
    first = _ask_existing_and_get(client, personal["h"], conv_id, "오늘 식비 15,000원 등록해줘")
    first_id = (first.get("meta_json") or {})["proposal_id"]
    cancel = client.post(f"/api/v1/assistant/proposals/{first_id}/cancel", headers=personal["h"], json={})
    assert cancel.status_code == 200, cancel.text

    second = _ask_existing_and_get(client, personal["h"], conv_id, "오늘 식비 15,000원 새로 등록해줘")
    second_meta = second.get("meta_json") or {}
    assert second_meta.get("proposal_id")
    assert second_meta["proposal_id"] != first_id
    old = client.get(f"/api/v1/assistant/proposals/{first_id}", headers=personal["h"]).json()
    assert old["status"] == "cancelled"
    assert second_meta.get("proposal_followup_updated") is not True


def test_short_followup_misclassified_as_query_is_routed_to_write(personal, client, sync_pipeline, monkeypatch):
    """진행 중 제안이 있는 짧은 후속 입력은 followup_query 오분류를 write로 복구한다."""
    resp = client.post("/api/v1/accounts", headers=personal["h"],
                       json={"name": "신한은행", "type": "bank", "initial_balance": 0})
    assert resp.status_code in (200, 201), resp.text
    shinhan_id = resp.json()["id"]

    initial = {
        "action_type": "b2c_create_expense",
        "fields": {"txn_date": "2026-12-08", "amount": 15000, "category_name": "식비"},
        "missing": [], "summary": "식비 15,000원 지출",
    }
    followup_unsupported = {
        "action_type": None, "fields": {}, "missing": [], "summary": "후속 입력을 판단하지 못함",
    }
    extraction_payloads = [initial, followup_unsupported]
    followup_intent = {"intent": "followup_query", "tools": [{"code": "b2c_finance_overview", "params": {}}],
                       "write_summary": None, "clarification_question": None, "chat_answer": None, "unsupported_reason": None}

    def completer(system_prompt, user_prompt, json_mode=True):
        if "의도 분류기" in system_prompt:
            payload = followup_intent if "신한은행 계좌로 해줘" in user_prompt else _intent_write()
            return FakeCompletion(json.dumps(payload, ensure_ascii=False))
        if "구조화된 데이터를 추출" in system_prompt:
            payload = extraction_payloads.pop(0) if extraction_payloads else followup_unsupported
            return FakeCompletion(json.dumps(payload, ensure_ascii=False))
        return FakeCompletion("안내")

    monkeypatch.setattr(chat_service, "completer_override", completer)
    conv_id = _new_conversation(client, personal["h"])
    first = _ask_existing_and_get(client, personal["h"], conv_id, "오늘 식비 15,000원 등록해줘")
    first_id = (first.get("meta_json") or {})["proposal_id"]

    second = _ask_existing_and_get(client, personal["h"], conv_id, "신한은행 계좌로 해줘")
    meta = second.get("meta_json") or {}
    assert meta.get("write_followup_forced") is True
    assert meta.get("write_followup_entity_fallback") is True
    assert meta.get("write_followup_entity_fallback_fields") == ["account_name"]
    assert meta.get("proposal_id") == first_id
    prop = client.get(f"/api/v1/assistant/proposals/{first_id}", headers=personal["h"]).json()
    assert prop["payload_json"]["account_id"] == shinhan_id
    assert prop["status"] in ("review_ready", "pending_approval")


def test_partial_extraction_followup_entity_is_backfilled(personal, client, sync_pipeline, monkeypatch):
    """extraction 성공 응답이 후속 엔티티를 누락해도 서버가 명시된 계좌만 보완한다."""
    resp = client.post("/api/v1/accounts", headers=personal["h"],
                       json={"name": "신한은행", "type": "bank", "initial_balance": 0})
    assert resp.status_code in (200, 201), resp.text
    shinhan_id = resp.json()["id"]

    initial = {
        "action_type": "b2c_create_expense",
        "fields": {"txn_date": "2026-12-08", "amount": 15000, "category_name": "식비"},
        "missing": [], "summary": "식비 15,000원 지출",
    }
    partial_followup = {
        "action_type": "b2c_create_expense",
        "fields": {"txn_date": "2026-12-08", "amount": 15000, "category_name": "식비"},
        "missing": [], "summary": "계좌 누락 후속 응답",
    }
    monkeypatch.setattr(chat_service, "completer_override",
                        capturing_write_completer([initial, partial_followup], []))

    conv_id = _new_conversation(client, personal["h"])
    first = _ask_existing_and_get(client, personal["h"], conv_id, "오늘 식비 15,000원 등록해줘")
    first_id = (first.get("meta_json") or {})["proposal_id"]
    second = _ask_existing_and_get(client, personal["h"], conv_id, "신한은행 계좌로 해줘")
    meta = second.get("meta_json") or {}

    assert meta.get("proposal_id") == first_id
    assert meta.get("write_followup_entity_fallback") is True
    assert meta.get("write_followup_entity_fallback_fields") == ["account_name"]
    prop = client.get(f"/api/v1/assistant/proposals/{first_id}", headers=personal["h"]).json()
    assert prop["payload_json"]["account_id"] == shinhan_id
    assert prop["status"] in ("review_ready", "pending_approval")
