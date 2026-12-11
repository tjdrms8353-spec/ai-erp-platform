"""LLM 추론 동시성 자원 관리.

로컬 Ollama는 단일 PC 자원을 사용하므로 문서 분석과 AI 비서가 동시에 여러 추론을
시작하면 메모리/CPU 경합이 발생할 수 있다. Provider 호출 전후만 짧게 감싸는
thread-safe semaphore를 공통으로 제공한다.
"""
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass

from app.core.config import get_settings
from app.core.exceptions import AppError


@dataclass(frozen=True)
class LLMResourceSnapshot:
    max_concurrent_jobs: int
    active_inferences: int
    waiting_inferences: int


class LLMResourceManager:
    """프로세스 내 LLM 추론 slot 관리자.

    FastAPI 요청 스레드와 백그라운드 분석 워커가 모두 sync Provider를 호출하므로
    asyncio가 아니라 threading.BoundedSemaphore를 사용한다.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._semaphore: threading.BoundedSemaphore | None = None
        self._limit = 0
        self._active = 0
        self._waiting = 0

    def _ensure_semaphore(self, limit: int) -> threading.BoundedSemaphore:
        limit = max(1, int(limit or 1))
        with self._lock:
            # 실행 중인 slot이 없을 때만 설정 변경을 반영한다.
            if self._semaphore is None or (self._limit != limit and self._active == 0 and self._waiting == 0):
                self._semaphore = threading.BoundedSemaphore(limit)
                self._limit = limit
            return self._semaphore

    @contextmanager
    def inference_slot(self, wait_timeout_seconds: int | None = None):
        settings = get_settings()
        semaphore = self._ensure_semaphore(settings.llm_max_concurrent_jobs)
        timeout = max(1, int(wait_timeout_seconds or settings.llm_timeout_seconds or 60))
        with self._lock:
            self._waiting += 1
        started = time.monotonic()
        acquired = semaphore.acquire(timeout=timeout)
        waited_ms = int((time.monotonic() - started) * 1000)
        with self._lock:
            self._waiting -= 1
        if not acquired:
            raise AppError(
                detail="다른 LLM 추론이 실행 중입니다. 잠시 후 다시 시도해주세요",
                code="LLM_CONCURRENCY_LIMIT",
                status_code=429,
            )
        with self._lock:
            self._active += 1
        try:
            yield {"waited_ms": waited_ms}
        finally:
            with self._lock:
                self._active -= 1
            semaphore.release()

    def snapshot(self) -> LLMResourceSnapshot:
        settings = get_settings()
        self._ensure_semaphore(settings.llm_max_concurrent_jobs)
        with self._lock:
            return LLMResourceSnapshot(
                max_concurrent_jobs=self._limit or max(1, settings.llm_max_concurrent_jobs),
                active_inferences=self._active,
                waiting_inferences=self._waiting,
            )


llm_resources = LLMResourceManager()
