"""파일 저장소 추상화 — 환경변수 기반 백엔드 선택.

로컬 개발은 local 저장소. 향후 외부 객체 저장소(S3 호환 등)는 동일 인터페이스 구현으로 추가.
Render 등 임시 파일시스템 환경에서의 영구 저장은 상용 배포 전 별도 검토 사항(문서 참조).
"""
from app.core.config import get_settings
from app.services.storage.base import StorageBackend
from app.services.storage.local import LocalStorage

__all__ = ["StorageBackend", "LocalStorage", "get_storage"]


def get_storage() -> StorageBackend:
    """설정된 저장소 백엔드 인스턴스를 반환한다."""
    settings = get_settings()
    if settings.storage_backend == "local":
        return LocalStorage(settings.storage_local_path)
    if settings.storage_backend == "s3":
        from app.services.storage.s3 import S3StorageBackend
        return S3StorageBackend(
            endpoint=settings.s3_endpoint, bucket=settings.s3_bucket,
            access_key=settings.s3_access_key, secret_key=settings.s3_secret_key,
            region=getattr(settings, "s3_region", "auto") or "auto",
        )
    raise RuntimeError(f"지원하지 않는 저장소 백엔드: {settings.storage_backend}")

def get_backend_by_name(name: str) -> StorageBackend:
    """파일에 기록된 백엔드명으로 저장소 해석 — R2 전환 후에도 기존 local 파일 조회 호환."""
    settings = get_settings()
    if name == "s3":
        from app.services.storage.s3 import S3StorageBackend
        return S3StorageBackend(
            endpoint=settings.s3_endpoint, bucket=settings.s3_bucket,
            access_key=settings.s3_access_key, secret_key=settings.s3_secret_key,
            region=getattr(settings, "s3_region", "auto") or "auto",
        )
    return LocalStorage(settings.storage_local_path)
