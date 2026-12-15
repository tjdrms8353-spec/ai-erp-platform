"""AI 업무 비서 LLM 완성 호출 — 문서 분석 analyze()와 분리된 범용 completion.

- 동일한 Ollama 로컬 서버·qwen3:4b·think:false·토큰 상한·동시 추론 slot을 공유한다.
- 문서 분석 프롬프트 버전(pv2/sv1)과 구분되는 비서 프롬프트 버전(apv2)을 사용한다.
- 외부 Provider는 기존 정책대로 사용하지 않는다.
- 실제 추론만 is_real_llm=True — Mock/규칙 기반 대체는 False로 명확히 구분한다.
"""
import time
from dataclasses import dataclass

import httpx

from app.core.config import get_settings
from app.core.exceptions import AppError
from app.services.llm.base import get_provider
from app.services.llm.resources import llm_resources

ASSISTANT_PROMPT_VERSION = "apv2"


@dataclass
class CompletionResult:
    content: str
    provider: str
    model: str | None
    input_tokens: int | None
    output_tokens: int | None
    elapsed_ms: int
    is_real_llm: bool


def complete(system_prompt: str, user_prompt: str, json_mode: bool = True,
             max_output_tokens: int | None = None) -> CompletionResult:
    """실제 LLM 완성 호출 — 공통 자원 slot 안에서 실행.

    provider가 실제 LLM(ollama/gemini)이 아니거나 사용 불가능하면 AppError — 호출 측에서
    규칙 기반 폴백 여부를 결정한다(자동 대체하지 않음).
    """
    provider = get_provider()
    if provider.name not in ("ollama", "gemini"):
        raise AppError(detail=f"현재 Provider({provider.name})는 실제 LLM 추론이 아닙니다",
                       code="LLM_NOT_REAL", status_code=503)
    ok, reason = provider.available()
    if not ok:
        raise AppError(detail="LLM 서버를 사용할 수 없습니다", code=reason or "LLM_SERVER_UNAVAILABLE", status_code=503)
    if provider.name == "gemini":
        return _complete_gemini(system_prompt, user_prompt, json_mode, max_output_tokens)
    return _complete_ollama(system_prompt, user_prompt, json_mode, max_output_tokens)


def _complete_gemini(system_prompt: str, user_prompt: str, json_mode: bool,
                     max_output_tokens: int | None) -> CompletionResult:
    """Gemini generateContent 호출 — 무료 티어 전용.

    - 입력은 gemini_max_input_chars로 절단(외부 전송 데이터 최소화)
    - 429(무료 할당량 초과)는 재시도 없이 명확한 오류 — 유료 전환 경로는 존재하지 않는다
    - 타임아웃·네트워크 오류도 안전한 AppError로 변환
    """
    settings = get_settings()
    provider = get_provider()
    max_chars = int(getattr(settings, "gemini_max_input_chars", 12000) or 12000)
    # 외부 전송 전 민감정보 마스킹 → 길이 절단(이중 최소화). 단, 이름·금액 등 비정형은 잔여 위험
    from app.services.llm.redact import redact_sensitive_with_count
    user_prompt, redacted_count = redact_sensitive_with_count(user_prompt)
    if redacted_count:
        import logging
        logging.getLogger("app.llm").info("gemini 전송 전 민감 패턴 %d건 마스킹됨", redacted_count)
    user_prompt = user_prompt[:max_chars]
    # 최종 검증 계층 — 가명화를 빠져나간 민감 데이터가 남아 있으면 외부 전송 자체를 차단.
    # ① 패턴 마스킹 잔여(재검사) ② 금액 표현(가명화되었어야 함) ③ 조회 결과 JSON 키
    # (total_amount 등 — 내부 데이터가 프롬프트에 섞인 증거) ④ 대화 기록 라벨.
    import re as _re
    from app.services.llm.redact import redact_sensitive_with_count as _rsc
    violations = []
    _rsc(user_prompt)  # 패턴은 위에서 이미 치환됨 — 여기서는 구조적 위반만 검사
    if _re.search(r"\d[\d,]*\s*(?:만|억|천|백)?\s*원", user_prompt):
        violations.append("AMOUNT_LITERAL")
    for key in ("total_amount", "receivable_amount", "paid_date", "biz_no", "customer_name",
                "unit_price", "quantity", "resident", "account_number"):
        if key in user_prompt:
            violations.append("INTERNAL_FIELD:" + key)
            break
    if "사용자:" in user_prompt or "AI:" in user_prompt:
        violations.append("CONVERSATION_HISTORY")
    if violations:
        import logging
        logging.getLogger("app.llm").warning("gemini 외부 전송 차단 — 페이로드 검증 위반: %s", violations)
        raise AppError(detail="요청을 안전하게 처리할 수 없어 외부 AI 호출을 중단했습니다",
                       code="LLM_PAYLOAD_BLOCKED", status_code=503)
    timeout = getattr(settings, "llm_assistant_timeout_seconds", 300)
    url = f"{provider.base_url}/models/{provider.model}:generateContent"
    generation = {
        "temperature": 0,
        "maxOutputTokens": max_output_tokens or settings.llm_max_output_tokens,
    }
    if json_mode:
        generation["responseMimeType"] = "application/json"
    payload = {
        "system_instruction": {"parts": [{"text": system_prompt}]},
        "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
        "generationConfig": generation,
    }
    start = time.monotonic()
    with llm_resources.inference_slot():
        try:
            r = httpx.post(url, json=payload, timeout=timeout,
                           headers={"x-goog-api-key": provider.api_key})
        except httpx.TimeoutException as exc:
            raise AppError(detail="LLM 처리 시간이 초과되었습니다", code="LLM_TIMEOUT", status_code=504) from exc
        except httpx.HTTPError as exc:
            raise AppError(detail="외부 LLM 서버에 연결할 수 없습니다", code="LLM_SERVER_UNAVAILABLE", status_code=503) from exc
    if r.status_code == 429:
        raise AppError(detail="Gemini 무료 사용량을 초과했습니다. 잠시 후 다시 시도하세요",
                       code="LLM_RATE_LIMITED", status_code=503)
    if r.status_code in (400, 401, 403):
        raise AppError(detail="Gemini API 키가 유효하지 않거나 권한이 없습니다",
                       code="LLM_API_KEY_INVALID", status_code=503)
    if r.status_code != 200:
        raise AppError(detail="외부 LLM 서버 오류가 발생했습니다", code="LLM_SERVER_ERROR", status_code=502)

    data = r.json()
    elapsed = int((time.monotonic() - start) * 1000)
    try:
        content = data["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, TypeError):
        raise AppError(detail="외부 LLM 응답 형식이 올바르지 않습니다", code="LLM_BAD_RESPONSE", status_code=502)
    usage = data.get("usageMetadata") or {}
    return CompletionResult(
        content=content,
        provider="gemini",
        model=provider.model,
        input_tokens=usage.get("promptTokenCount"),
        output_tokens=usage.get("candidatesTokenCount"),
        elapsed_ms=elapsed,
        is_real_llm=True,
    )


def _complete_ollama(system_prompt: str, user_prompt: str, json_mode: bool,
                     max_output_tokens: int | None) -> CompletionResult:
    settings = get_settings()
    provider = get_provider()

    base_url = getattr(settings, "ollama_base_url", "http://127.0.0.1:11434").rstrip("/")
    timeout = getattr(settings, "llm_assistant_timeout_seconds", 300)
    payload = {
        "model": provider.model or "qwen3:4b",
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "stream": False,
        "think": False,
        "options": {
            "num_predict": max_output_tokens or settings.llm_max_output_tokens,
            "temperature": 0,
        },
    }
    if json_mode:
        payload["format"] = "json"

    start = time.monotonic()
    with llm_resources.inference_slot():
        try:
            r = httpx.post(f"{base_url}/api/chat", json=payload, timeout=timeout)
        except httpx.TimeoutException as exc:
            raise AppError(detail="LLM 처리 시간이 초과되었습니다", code="LLM_TIMEOUT", status_code=504) from exc
        except httpx.HTTPError as exc:
            raise AppError(detail="LLM 서버에 연결할 수 없습니다", code="LLM_SERVER_UNAVAILABLE", status_code=503) from exc
    if r.status_code != 200:
        raise AppError(detail="LLM 서버 오류가 발생했습니다", code="LLM_SERVER_ERROR", status_code=502)

    data = r.json()
    elapsed = int((time.monotonic() - start) * 1000)
    return CompletionResult(
        content=(data.get("message") or {}).get("content") or "",
        provider="ollama",
        model=payload["model"],
        input_tokens=data.get("prompt_eval_count"),
        output_tokens=data.get("eval_count"),
        elapsed_ms=elapsed,
        is_real_llm=True,
    )
