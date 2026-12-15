"""공통 파일 업로드/조회/삭제 서비스 — 검증·중복 검사·정합성 보상 처리.

검증 순서: 확장자 화이트리스트 → 크기 상한(스트리밍 계측) → 시그니처 → 형식 무결성
(PDF EOF 마커, 이미지 Pillow 디코딩+픽셀 상한) → SHA-256 중복 → 저장 → DB 등록.

정합성: 로컬 저장소는 원자적 tmp→final 이동. DB 등록 실패 시 저장된 파일을 삭제해 보상.
파일시스템과 DB를 하나의 트랜잭션으로 묶을 수 없으므로 고아 파일 정리 정책을 둔다(문서 참조).
"""
import hashlib
import io
import uuid
from datetime import date, datetime, timezone

from fastapi import UploadFile
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError
from app.db.models.core import User
from app.db.models.files import UploadedFile
from app.services.storage import get_storage

# ── 업로드 제한 정책(환경변수 조정 가능 — 기본 20MB) ──
from app.core.config import get_settings

def _max_bytes() -> int:
    return getattr(get_settings(), "upload_max_mb", 20) * 1024 * 1024

# 픽셀 폭탄 방지 상한(약 1.2억 픽셀 — A4 300dpi 기준 여유). Pillow 자체 상한도 함께 적용
MAX_IMAGE_PIXELS = 120_000_000

ALLOWED: dict[str, dict] = {
    "pdf": {"mime": "application/pdf", "sig": b"%PDF-"},
    "jpg": {"mime": "image/jpeg", "sig": b"\xff\xd8\xff"},
    "jpeg": {"mime": "image/jpeg", "sig": b"\xff\xd8\xff"},
    "png": {"mime": "image/png", "sig": b"\x89PNG\r\n\x1a\n"},
}

MAX_FILENAME_LEN = 255
CHUNK = 1024 * 256  # 256KB 청크 — 전체 파일을 메모리에 올리지 않음


def _err(detail: str, code: str, status: int = 422) -> AppError:
    return AppError(detail=detail, code=code, status_code=status)


def _sanitize_filename(name: str) -> str:
    """표시용 파일명 정제 — 경로 조작 문자 제거, 길이 제한. 저장 경로에는 사용하지 않는다."""
    base = name.replace("\\", "/").split("/")[-1].strip()
    base = base.replace("\x00", "")
    if not base or base in (".", ".."):
        raise _err("유효하지 않은 파일명입니다", "INVALID_FILENAME", 400)
    if len(base) > MAX_FILENAME_LEN:
        raise _err("파일명이 너무 깁니다(255자 이내)", "FILENAME_TOO_LONG", 400)
    return base


def _extract_extension(filename: str) -> str:
    if "." not in filename:
        raise _err("파일 확장자가 없습니다", "NO_EXTENSION", 422)
    ext = filename.rsplit(".", 1)[-1].lower()
    if ext not in ALLOWED:
        raise _err(
            "지원하지 않는 파일 형식입니다(PDF·JPG·PNG만 가능)",
            "UNSUPPORTED_FILE_TYPE", 422,
        )
    return ext


async def _read_limited(upload: UploadFile) -> tuple[bytes, int]:
    """청크 단위로 읽으며 실제 바이트 수를 계측 — Content-Length 무관하게 상한 적용.

    상한 초과 시 즉시 중단한다. 최대 20MB 기본이라 검증 단계에서의 메모리 사용을 위해
    상한 이하 데이터는 bytes로 보관한다(스트리밍 저장은 저장 단계에서 청크로 처리).
    """
    limit = _max_bytes()
    buf = io.BytesIO()
    total = 0
    while True:
        chunk = await upload.read(CHUNK)
        if not chunk:
            break
        total += len(chunk)
        if total > limit:
            raise _err(
                f"파일 크기가 제한({limit // 1024 // 1024}MB)을 초과했습니다",
                "FILE_TOO_LARGE", 413,
            )
        buf.write(chunk)
    if total == 0:
        raise _err("빈 파일은 업로드할 수 없습니다", "EMPTY_FILE", 422)
    return buf.getvalue(), total


def _validate_content(data: bytes, ext: str) -> str:
    """시그니처+형식 무결성 검증 후 실제 MIME을 반환."""
    spec = ALLOWED[ext]
    if not data[:16].startswith(spec["sig"]):
        raise _err(
            "파일 내용이 확장자와 일치하지 않습니다(위장 가능성)",
            "SIGNATURE_MISMATCH", 422,
        )
    if ext == "pdf":
        # 손상 PDF 기본 검증 — EOF 마커가 파일 끝부분에 있어야 함(전체 파싱은 OCR 단계)
        tail = data[-2048:] if len(data) > 2048 else data
        if b"%%EOF" not in tail:
            raise _err("손상되었거나 완전하지 않은 PDF 파일입니다", "CORRUPT_PDF", 422)
        return spec["mime"]

    # 이미지 — Pillow로 실제 디코딩 검증 + 픽셀 상한(압축 폭탄 방지)
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
        with Image.open(io.BytesIO(data)) as img:
            img.verify()  # 디코딩 무결성 검증
    except Exception as exc:
        if "decompression bomb" in str(exc).lower():
            raise _err("비정상적으로 큰 이미지입니다", "IMAGE_TOO_LARGE", 422) from exc
        raise _err("손상되었거나 유효하지 않은 이미지 파일입니다", "CORRUPT_IMAGE", 422) from exc
    return spec["mime"]


async def upload_file_async(db: Session, workspace_id: int, actor: User, upload: UploadFile) -> tuple[UploadedFile, bool]:
    filename = _sanitize_filename(upload.filename or "")
    ext = _extract_extension(filename)
    data, size = await _read_limited(upload)
    mime = _validate_content(data, ext)

    sha = hashlib.sha256(data).hexdigest()

    # 동일 워크스페이스 내 중복 — 삭제되지 않은 동일 해시 파일이 있으면 재사용(중복 저장·메타데이터 방지)
    existing = db.scalar(
        select(UploadedFile).where(
            UploadedFile.workspace_id == workspace_id,
            UploadedFile.sha256 == sha,
            UploadedFile.deleted_at.is_(None),
        )
    )
    if existing is not None:
        write_audit(
            db, "file.upload_duplicate", workspace_id=workspace_id, user_id=actor.id,
            entity_type="uploaded_file", entity_id=existing.id,
            summary={"detail": "duplicate_reused", "original_name": filename},
        )
        db.commit()
        return existing, True

    from app.services.storage.quota import check_write_allowed
    check_write_allowed(db, size)  # 무료 제공량 보호 — 용량·월간 쓰기 제한 초과 시 차단

    storage = get_storage()
    key = uuid.uuid4().hex  # 서버 생성 식별자 — 원본 파일명과 무관
    # 저장: 원자적 tmp→final(LocalStorage). 실패 시 예외 전파, 임시 파일은 저장소가 정리
    storage.save(key, iter([data]))

    file = UploadedFile(
        workspace_id=workspace_id,
        uploader_id=actor.id,
        original_name=filename,
        storage_key=key,
        storage_backend=get_settings().storage_backend,
        mime_type=mime,
        extension=ext,
        size=size,
        sha256=sha,
        status="ready",
    )
    try:
        db.add(file)
        db.flush()
        write_audit(
            db, "file.upload", workspace_id=workspace_id, user_id=actor.id,
            entity_type="uploaded_file", entity_id=file.id,
            summary={"original_name": filename, "size": size, "sha256": sha},
        )
        db.commit()
    except BaseException:
        db.rollback()
        storage.delete(key)  # DB 등록 실패 보상 — 저장된 파일 제거(고아 파일 방지)
        raise

    # 응답 전 실제 저장 상태 확인 — 파일/DB 불일치 상태로 성공 반환하지 않음
    if not storage.exists(key):
        raise _err("파일 저장 상태 확인에 실패했습니다", "STORAGE_VERIFY_FAILED", 500)

    db.refresh(file)
    return file, False


def _get(db: Session, workspace_id: int, file_id: int) -> UploadedFile:
    file = db.scalar(
        select(UploadedFile).where(
            UploadedFile.id == file_id,
            UploadedFile.workspace_id == workspace_id,
            UploadedFile.deleted_at.is_(None),
        )
    )
    if file is None:
        raise _err("파일을 찾을 수 없습니다", "FILE_NOT_FOUND", 404)
    return file


def list_files(
    db: Session, workspace_id: int, page: int, size: int,
    q: str | None, ext: str | None, from_: date | None, to: date | None,
) -> tuple[list[UploadedFile], int]:
    conds = [UploadedFile.workspace_id == workspace_id, UploadedFile.deleted_at.is_(None)]
    if q:
        conds.append(UploadedFile.original_name.contains(q))
    if ext:
        conds.append(UploadedFile.extension == ext.lower().lstrip("."))
    if from_:
        conds.append(func.date(UploadedFile.created_at) >= from_.isoformat())
    if to:
        conds.append(func.date(UploadedFile.created_at) <= to.isoformat())

    total = db.scalar(select(func.count(UploadedFile.id)).where(*conds)) or 0
    items = list(db.scalars(
        select(UploadedFile).where(*conds)
        .order_by(UploadedFile.created_at.desc())
        .offset((page - 1) * size).limit(size)
    ).all())
    return items, total


def get_file(db: Session, workspace_id: int, file_id: int) -> UploadedFile:
    return _get(db, workspace_id, file_id)


def read_file_bytes(db: Session, workspace_id: int, file_id: int) -> tuple[UploadedFile, bytes]:
    file = _get(db, workspace_id, file_id)
    from app.services.storage import get_backend_by_name
    from app.services.storage.quota import check_read_allowed
    check_read_allowed()  # 월간 읽기 요청 자체 제한(근사치)
    storage = get_backend_by_name(getattr(file, "storage_backend", "local") or "local")  # 파일 기록 백엔드로 읽기 — 전환 호환
    if not storage.exists(file.storage_key):
        raise _err("저장소에서 파일을 찾을 수 없습니다", "FILE_MISSING_IN_STORAGE", 404)
    return file, storage.open_read(file.storage_key)


def _referenced(db: Session, file_id: int) -> str | None:
    """다른 데이터가 참조 중인지 확인 — 참조 중이면 사유 문자열 반환."""
    from app.db.models.b2c.document import PersonalDocument
    cnt = db.scalar(
        select(func.count(PersonalDocument.id)).where(
            PersonalDocument.file_id == file_id,
            PersonalDocument.deleted_at.is_(None),
        )
    ) or 0
    if cnt:
        return f"개인 문서 {cnt}건이 참조 중입니다"
    from app.db.models.ocr import OcrJob
    ocr_cnt = db.scalar(
        select(func.count(OcrJob.id)).where(
            OcrJob.uploaded_file_id == file_id,
            OcrJob.status.in_(("pending", "processing", "completed", "partial")),
            OcrJob.deleted_at.is_(None),
        )
    ) or 0
    if ocr_cnt:
        return f"OCR 작업 {ocr_cnt}건이 참조 중입니다"
    from app.db.models.analysis import AiAnalysis
    analysis_cnt = db.scalar(
        select(func.count(AiAnalysis.id)).where(
            AiAnalysis.uploaded_file_id == file_id,
            AiAnalysis.status.in_(("pending", "processing", "completed", "review")),
            AiAnalysis.deleted_at.is_(None),
        )
    ) or 0
    if analysis_cnt:
        return f"AI 분석 작업/결과 {analysis_cnt}건이 참조 중입니다"
    return None


def delete_file(db: Session, workspace_id: int, actor: User, file_id: int) -> None:
    """논리 삭제 — 참조 중인 파일은 삭제 차단(원본 증빙 보호 기반).

    물리 파일은 유지한다(감사·복구 가능). 참조가 없고 삭제된 파일의 물리 정리는
    별도 정리 작업의 안전 조건(논리 삭제 후 보존 기간 경과)에 따른다 — 문서 참조.
    참조 검사와 삭제 표시는 프로세스 내 파일 잠금으로 직렬화해 분석 요청과의 경합을 줄인다.
    """
    from app.services.file_locks import file_reference_lock

    with file_reference_lock(file_id):
        file = _get(db, workspace_id, file_id)
        reason = _referenced(db, file.id)
        if reason:
            raise _err(f"참조 중인 파일은 삭제할 수 없습니다({reason})", "FILE_IN_USE", 409)

        file.deleted_at = datetime.now(timezone.utc)
        db.add(file)
        write_audit(
            db, "file.delete", workspace_id=workspace_id, user_id=actor.id,
            entity_type="uploaded_file", entity_id=file.id,
            summary={"original_name": file.original_name},
        )
        db.commit()
