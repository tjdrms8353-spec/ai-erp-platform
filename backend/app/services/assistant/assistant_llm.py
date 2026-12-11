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

    provider가 ollama가 아니거나 사용 불가능하면 AppError — 호출 측에서
    규칙 기반 폴백 여부를 결정한다(자동 대체하지 않음).
    """
    settings = get_settings()
    provider = get_provider()
    if provider.name != "ollama":
        raise AppError(detail=f"현재 Provider({provider.name})는 실제 LLM 추론이 아닙니다",
                       code="LLM_NOT_REAL", status_code=503)
    ok, reason = provider.available()
    if not ok:
        raise AppError(detail="LLM 서버를 사용할 수 없습니다", code=reason or "LLM_SERVER_UNAVAILABLE", status_code=503)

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
