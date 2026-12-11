"""파일 참조 보호용 프로세스 내 잠금.

로컬 개발 단일 프로세스에서 파일 삭제와 OCR/AI 분석 요청이 동시에 실행될 때
참조 검사~상태 변경 사이의 경합을 줄인다. 다중 인스턴스/TiDB 환경에서는
DB 행 잠금·작업 큐 기반 추가 직렬화가 필요하며 이번 단계에서는 미검증으로 남긴다.
"""
import threading
from contextlib import contextmanager

_guard = threading.Lock()
_locks: dict[int, threading.Lock] = {}


@contextmanager
def file_reference_lock(file_id: int):
    """동일 파일에 대한 참조 검사/생성/삭제를 프로세스 내에서 직렬화."""
    with _guard:
        lock = _locks.setdefault(file_id, threading.Lock())
    lock.acquire()
    try:
        yield
    finally:
        lock.release()
