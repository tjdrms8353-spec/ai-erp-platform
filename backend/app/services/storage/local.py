"""로컬 파일시스템 저장소 — 업로드 파일은 소스코드와 분리된 설정 경로에 저장.

보안 규칙:
- 키는 [A-Za-z0-9-]만 허용(UUID 형태) — 경로 조작·상위 디렉터리 접근 방지
- 저장 루트 외부 경로 접근 불가
- 웹 공개 디렉터리가 아닌 별도 경로(인증 API로만 제공)
"""
import os
import re
from collections.abc import Iterator
from pathlib import Path

from app.services.storage.base import StorageBackend

_KEY_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9\-]{8,63}$")


class LocalStorage(StorageBackend):
    def __init__(self, root: str) -> None:
        self._root = Path(root).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if not _KEY_RE.match(key):
            raise ValueError("유효하지 않은 저장소 키입니다")
        path = (self._root / key).resolve()
        # 저장 루트 외부로 벗어나는 경로 차단(심볼릭 링크 포함)
        if self._root not in path.parents and path != self._root:
            raise ValueError("저장소 외부 경로 접근이 차단되었습니다")
        return path

    def save(self, key: str, chunks: Iterator[bytes]) -> int:
        path = self._path(key)
        tmp = path.with_suffix(".tmp")
        written = 0
        try:
            with open(tmp, "wb") as f:
                for chunk in chunks:
                    f.write(chunk)
                    written += len(chunk)
            os.replace(tmp, path)  # 원자적 이동 — 부분 저장 파일이 최종 경로에 남지 않음
        except BaseException:
            tmp.unlink(missing_ok=True)  # 실패 시 임시 파일 정리
            raise
        return written

    def open_read(self, key: str) -> bytes:
        return self._path(key).read_bytes()

    def exists(self, key: str) -> bool:
        try:
            return self._path(key).is_file()
        except ValueError:
            return False

    def delete(self, key: str) -> None:
        try:
            self._path(key).unlink(missing_ok=True)
        except ValueError:
            pass

    def size(self, key: str) -> int:
        return self._path(key).stat().st_size
