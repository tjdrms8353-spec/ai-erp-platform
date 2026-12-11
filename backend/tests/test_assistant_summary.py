"""장기 대화 요약 결정적 테스트 — 원본 보존·버전 관리·폴백·승인 표현 배제."""
import json

import pytest
from fastapi.testclient import TestClient

from app.db.models.assistant import AssistantConversation, AssistantMessage
from app.db.session import get_db
from app.main import app
from app.services.assistant import summarize as summary_service


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client, email):
    resp = client.post("/api/v1/auth/register", json={
        "email": email, "password": "password123", "display_name": "사용자", "workspace_type": "PERSONAL",
    })
    assert resp.status_code == 201
    return resp.json()


def _make_conv(db_session, client):
    data = _register(client, "sum-me@example.com")
    token = client.post("/api/v1/auth/login", json={"email": "sum-me@example.com", "password": "password123"}).json()["access_token"]
    ws = data["workspaces"][0]["id"]
    h = {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(ws)}
    conv_id = client.post("/api/v1/assistant/conversations", headers=h, json={}).json()["id"]
    conv = db_session.get(AssistantConversation, conv_id)
    return conv, h


def _add_messages(db_session, conv, n):
    for i in range(n):
        role = "user" if i % 2 == 0 else "assistant"
        db_session.add(AssistantMessage(
            conversation_id=conv.id, workspace_id=conv.workspace_id, role=role,
            content=f"메시지 {i}: 지난달 매출 조회" if role == "user" else f"답변 {i}",
            status="completed",
        ))
    db_session.flush()


class FakeCompletion:
    def __init__(self, content):
        self.content = content
        self.input_tokens = 5
        self.output_tokens = 5
        self.is_real_llm = False


def test_refresh_summary_creates_versioned_summary(db_session, client):
    conv, _ = _make_conv(db_session, client)
    _add_messages(db_session, conv, 18)
    before_count = db_session.query(AssistantMessage).filter_by(conversation_id=conv.id).count()

    ok = summary_service.refresh_summary(db_session, conv, completer=lambda s, u, json_mode=True: FakeCompletion(
        json.dumps({"summary": "사용자가 지난달 매출과 미수금을 반복 조회함. 거래처 한빛전자 언급."})
    ))
    assert ok
    assert conv.context_summary and "매출" in conv.context_summary
    meta = conv.context_summary_meta
    assert meta["version"] == 1
    assert meta["covered_message_count"] == 18
    assert meta["generated_at"]
    # 원본 메시지 보존
    assert db_session.query(AssistantMessage).filter_by(conversation_id=conv.id).count() == before_count

    # 두 번째 갱신 — 버전 증가
    ok2 = summary_service.refresh_summary(db_session, conv, completer=lambda s, u, json_mode=True: FakeCompletion(
        json.dumps({"summary": "갱신된 요약"})
    ))
    assert ok2 and conv.context_summary_meta["version"] == 2


def test_summary_failure_keeps_existing(db_session, client):
    conv, _ = _make_conv(db_session, client)
    _add_messages(db_session, conv, 18)
    conv.context_summary = "기존 요약"
    conv.context_summary_meta = {"version": 3, "covered_message_count": 10}
    db_session.flush()

    def bad_completer(s, u, json_mode=True):
        raise RuntimeError("LLM down")
    ok = summary_service.refresh_summary(db_session, conv, completer=bad_completer)
    assert not ok
    assert conv.context_summary == "기존 요약"  # 폴백 — 기존 유지
    assert conv.context_summary_meta["version"] == 3

    def bad_json(s, u, json_mode=True):
        return FakeCompletion("JSON이 아님")
    assert not summary_service.refresh_summary(db_session, conv, completer=bad_json)
    assert conv.context_summary == "기존 요약"


def test_needs_summary_thresholds(db_session, client):
    conv, _ = _make_conv(db_session, client)
    _add_messages(db_session, conv, 10)
    assert not summary_service.needs_summary(db_session, conv)  # 임계 미달
    _add_messages(db_session, conv, 8)  # 총 18
    assert summary_service.needs_summary(db_session, conv)
    conv.context_summary_meta = {"version": 1, "covered_message_count": 18}
    assert not summary_service.needs_summary(db_session, conv)  # 커버됨


def test_summary_input_excludes_approval_phrases(db_session, client):
    """승인·진행만 있는 발화는 요약 입력에서 제외한다."""
    conv, _ = _make_conv(db_session, client)
    msgs = [
        AssistantMessage(conversation_id=conv.id, workspace_id=conv.workspace_id,
                         role="user", content="승인해줘 진행해줘", status="completed"),
        AssistantMessage(conversation_id=conv.id, workspace_id=conv.workspace_id,
                         role="user", content="지난달 매출을 조회해줘", status="completed"),
    ]
    text = summary_service._serialize(msgs)
    assert "승인해줘" not in text
    assert "지난달 매출" in text
    assert "승인" in summary_service.SYSTEM_PROMPT and "포함하지 않습니다" in summary_service.SYSTEM_PROMPT


def test_summary_input_excludes_failed_ai_responses(db_session, client):
    """실패·타임아웃·미지원 안내 응답은 요약 입력에서 제외하고 원본은 유지한다."""
    conv, _ = _make_conv(db_session, client)
    msgs = [
        AssistantMessage(conversation_id=conv.id, workspace_id=conv.workspace_id,
                         role="user", content="지난달 매출을 조회해줘", status="completed"),
        AssistantMessage(conversation_id=conv.id, workspace_id=conv.workspace_id,
                         role="assistant", content="죄송하지만 해당 요청은 지원하지 않습니다.", status="completed",
                         meta_json={"write_blocked": True}),
        AssistantMessage(conversation_id=conv.id, workspace_id=conv.workspace_id,
                         role="assistant", content="처리 시간이 초과되었습니다. 잠시 후 다시 시도해주세요.",
                         status="failed", error_code="TIMEOUT"),
        AssistantMessage(conversation_id=conv.id, workspace_id=conv.workspace_id,
                         role="assistant", content="지난달 매출 화제를 확인했습니다.", status="completed"),
    ]
    text = summary_service._serialize(msgs)
    assert "지원하지 않습니다" not in text
    assert "처리 시간이 초과" not in text
    assert "지난달 매출을 조회해줘" in text
    assert "지난달 매출 화제" in text


def test_build_context_block_with_summary(db_session, client):
    conv, _ = _make_conv(db_session, client)
    conv.context_summary = "이전에 매출 조회함"
    conv.context_summary_meta = {"version": 2}
    lines = summary_service.build_context_block(conv, ["사용자: 최근 질문"])
    assert len(lines) == 2
    assert "요약 v2" in lines[0]
    assert "과거 확인 값" in lines[0]  # 수치 재사용 금지 안내 포함
    assert lines[1] == "사용자: 최근 질문"
