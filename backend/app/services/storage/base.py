"""저장소 백엔드 인터페이스 — 구현체는 local/외부 객체 저장소 등으로 교체 가능."""
from abc import ABC, abstractmethod
from collections.abc import Iterator


class StorageBackend(ABC):
    """파일 저장소 추상 인터페이스.

    키는 서버가 생성한 안전한 식별자(UUID 등)만 허용한다 — 원본 파일명·경로 문자열 금지.
    """

    @abstractmethod
    def save(self, key: str, chunks: Iterator[bytes]) -> int:
        """청크 스트림을 저장하고 실제 저장된 바이트 수를 반환한다."""

    @abstractmethod
    def open_read(self, key: str) -> bytes:
        """파일 전체를 읽어 반환한다(다운로드용 — 대용량은 스트리밍 확장 검토)."""

    @abstractmethod
    def exists(self, key: str) -> bool:
        """파일 존재 여부."""

    @abstractmethod
    def delete(self, key: str) -> None:
        """파일을 삭제한다. 없어도 오류로 처리하지 않는다."""

    @abstractmethod
    def size(self, key: str) -> int:
        """저장된 파일 크기(바이트). 없으면 FileNotFoundError."""
