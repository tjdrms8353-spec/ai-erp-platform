"""Gemini Provider 연동 테스트 — 실제 외부 호출 없이 httpx를 가짜로 대체."""
import httpx
import pytest

from app.core.exceptions import AppError
from app.services.assistant.assistant_llm import complete
from app.services.llm.base import get_provider_by_name


def _gemini_settings(monkeypatch):
    import app.core.config as cfg
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_EXTERNAL_ENABLED", "true")
    monkeypatch.setenv("LLM_API_KEY", "test-key-dummy")
    monkeypatch.setenv("AI_VERIFICATION_ENV", "true")
    cfg.get_settings.cache_clear()
    yield
    cfg.get_settings.cache_clear()


@pytest.fixture
def gemini_env(monkeypatch):
    yield from _gemini_settings(monkeypatch)


def _fake_response(status=200, payload=None):
    class R:
        status_code = status
        def json(self):
            return payload or {}
    return R()


GOOD = {"candidates": [{"content": {"parts": [{"text": '{"intent":"read"}'}]}}],
        "usageMetadata": {"promptTokenCount": 10, "candidatesTokenCount": 5}}


def test_provider_blocked_without_external_enabled(monkeypatch):
    import app.core.config as cfg
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_EXTERNAL_ENABLED", "false")
    monkeypatch.setenv("LLM_API_KEY", "x")
    cfg.get_settings.cache_clear()
    with pytest.raises(AppError) as e:
        get_provider_by_name("gemini")
    assert e.value.code == "LLM_EXTERNAL_DISABLED"
    cfg.get_settings.cache_clear()


def test_provider_blocked_without_key(monkeypatch):
    import app.core.config as cfg
    monkeypatch.setenv("LLM_PROVIDER", "gemini")
    monkeypatch.setenv("LLM_EXTERNAL_ENABLED", "true")
    monkeypatch.setenv("LLM_API_KEY", "")
    cfg.get_settings.cache_clear()
    with pytest.raises(AppError) as e:
        get_provider_by_name("gemini")
    assert e.value.code == "LLM_API_KEY_MISSING"
    cfg.get_settings.cache_clear()


def test_complete_success(gemini_env, monkeypatch):
    captured = {}
    def fake_post(url, json=None, timeout=None, headers=None):
        captured["url"] = url
        captured["json"] = json
        captured["headers"] = headers
        return _fake_response(200, GOOD)
    monkeypatch.setattr(httpx, "post", fake_post)
    result = complete("sys", "user 질문", json_mode=True)
    assert result.is_real_llm is True
    assert result.provider == "gemini"
    assert result.content == '{"intent":"read"}'
    assert result.input_tokens == 10
    assert "generateContent" in captured["url"]
    assert captured["headers"]["x-goog-api-key"] == "test-key-dummy"
    assert captured["json"]["generationConfig"]["responseMimeType"] == "application/json"
    assert captured["json"]["system_instruction"]["parts"][0]["text"] == "sys"


def test_input_truncated_for_privacy(gemini_env, monkeypatch):
    captured = {}
    def fake_post(url, json=None, timeout=None, headers=None):
        captured["len"] = len(json["contents"][0]["parts"][0]["text"])
        return _fake_response(200, GOOD)
    monkeypatch.setattr(httpx, "post", fake_post)
    complete("sys", "가" * 20000)
    assert captured["len"] <= 12000


def test_rate_limit_no_retry(gemini_env, monkeypatch):
    calls = []
    def fake_post(url, json=None, timeout=None, headers=None):
        calls.append(1)
        return _fake_response(429)
    monkeypatch.setattr(httpx, "post", fake_post)
    with pytest.raises(AppError) as e:
        complete("sys", "q")
    assert e.value.code == "LLM_RATE_LIMITED"
    assert len(calls) == 1  # 재시도 폭주 없음


def test_invalid_key(gemini_env, monkeypatch):
    monkeypatch.setattr(httpx, "post", lambda *a, **k: _fake_response(403))
    with pytest.raises(AppError) as e:
        complete("sys", "q")
    assert e.value.code == "LLM_API_KEY_INVALID"


def test_timeout(gemini_env, monkeypatch):
    def fake_post(*a, **k):
        raise httpx.TimeoutException("t")
    monkeypatch.setattr(httpx, "post", fake_post)
    with pytest.raises(AppError) as e:
        complete("sys", "q")
    assert e.value.code == "LLM_TIMEOUT"


def test_rules_provider_still_not_real(monkeypatch):
    import app.core.config as cfg
    monkeypatch.setenv("LLM_PROVIDER", "rules")
    cfg.get_settings.cache_clear()
    with pytest.raises(AppError) as e:
        complete("sys", "q")
    assert e.value.code == "LLM_NOT_REAL"
    cfg.get_settings.cache_clear()


def test_redact_applied_before_send(gemini_env, monkeypatch):
    """전송 페이로드에 민감정보가 마스킹되어 포함되는지 검증."""
    captured = {}
    def fake_post(url, json=None, timeout=None, headers=None):
        captured["text"] = json["contents"][0]["parts"][0]["text"]
        return _fake_response(200, GOOD)
    monkeypatch.setattr(httpx, "post", fake_post)
    complete("sys", "거래처 전화 010-1234-5678 메일 boss@corp.com 금액 5000")
    assert "010-1234-5678" not in captured["text"]
    assert "boss@corp.com" not in captured["text"]
    assert "[전화번호]" in captured["text"]
    assert "5000" in captured["text"]  # 금액은 기능 보존을 위해 유지(문서화된 잔여 위험)


def test_redact_unit():
    from app.services.llm.redact import redact_sensitive
    r = redact_sensitive("사업자 123-45-67890 주민 900101-1234567 카드 1234-5678-9012-3456")
    assert "[사업자번호]" in r and "[주민번호]" in r and "[카드번호]" in r
    assert redact_sensitive("") == ""

def test_provider_selection_gemini(gemini_env):
    """gemini 선택 시 Provider가 gemini로 생성된다 — 보호는 파이프라인 구조가 담당."""
    from app.services.llm.base import get_provider
    provider = get_provider()
    assert provider.name == "gemini"


def test_analysis_uses_rules_not_gemini(gemini_env):
    """문서 분석은 gemini 모드에서도 내부 rules로 강제 — OCR 원문 외부 전송 차단."""
    from app.services.analysis import _current_provider
    provider = _current_provider()
    assert provider.name == "rules"


def test_pseudonymizer_mask_unmap():
    """비정형 민감정보 가명화 — 금액·이름·거래처명이 구조만 남기고 치환되고 복원된다."""
    from app.services.llm.pseudonym import Pseudonymizer
    p = Pseudonymizer(["한빛상사"])
    masked = p.mask("한빛상사에 50만원 입금, '홍길동' 확인")
    assert "한빛상사" not in masked and "50만원" not in masked and "홍길동" not in masked
    restored = p.unmap({"name": "[거래처1]", "amount": "[금액1]"})
    assert restored["name"] == "한빛상사" and restored["amount"] == "50만원"
