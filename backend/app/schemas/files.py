"""공통 파일 API 스키마 — 내부 저장 경로·절대 경로·환경정보는 응답에 포함하지 않는다."""
from datetime import datetime

from pydantic import BaseModel


class FileResponse(BaseModel):
    id: int
    original_name: str  # 표시용 — 프론트에서 텍스트로 이스케이프 렌더
    mime_type: str
    extension: str
    size: int
    sha256: str
    status: str
    created_at: datetime
    duplicate: bool = False  # 동일 워크스페이스 내 동일 내용 파일이 이미 있어 기존 파일을 반환한 경우

    model_config = {"from_attributes": True}
