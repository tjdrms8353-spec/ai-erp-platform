"""Mock LLM Provider — 테스트 전용. 실제 AI 분석과 명확히 구분(is_real_llm=False).

미리 저장된 정답을 반환하더라도 실제 AI 정확도로 보고하지 않는다.
"""
import time

from app.services.llm.base import BaseLLMProvider, LLMResult


class MockLLMProvider(BaseLLMProvider):
    name = "mock"
    model = "mock-echo"
    model_version = "0"

    def available(self) -> tuple[bool, str | None]:
        return True, None

    def analyze(self, text: str, pages: list) -> LLMResult:
        start = time.monotonic()
        return LLMResult(
            doc_type="unknown",
            extracted={},
            evidence={},
            warnings=["Mock Provider — 실제 분석이 아닌 테스트 응답입니다"],
            needs_review=True,
            input_tokens=len(text) // 4,  # 추정치 — 실제 토큰 아님
            output_tokens=0,
            elapsed_ms=int((time.monotonic() - start) * 1000),
            is_real_llm=False,
        )
