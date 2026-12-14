"""OCR 작업 관리 — 생성·중복 방지·실행·상태 복구.

실행 구조: DB 상태 기반 + 인메모리 워커 스레드(로컬 개발용, 동시 1개).
서버 재시작 시 처리 중(processing) 작업은 failed(interrupted)로 복구 — 인메모리 실행의
내구성 한계이며 운영 환경 작업 큐(Celery 등) 확장은 추후 과제.
"""
import threading
import time
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.db.models.files import UploadedFile
from app.db.models.ocr import PREPROCESS_VERSION, OcrJob
from app.services.ocr.engine import ocr_available
from app.services.ocr.extract import extract_document
from app.services.storage import get_storage


def _settings_key(languages: str) -> str:
    """재사용 키 — 엔진/버전/언어/전처리 버전이 같을 때만 기존 결과 재사용."""
    try:
        from app.services.ocr.engine import tesseract_version
        ver = tesseract_version()
    except Exception:
        ver = "unknown"
    return f"tesseract:{ver}:lang={languages}:pp={PREPROCESS_VERSION}"


def _err(detail: str, code: str, status: int = 422) -> AppError:
    return AppError(detail=detail, code=code, status_code=status)


def request_ocr(db: Session, workspace_id: int, user_id: int, file_id: int,
                languages: str | None = None) -> tuple[OcrJob, bool]:
    """OCR 요청 — (job, reused).

    - 동일 파일+동일 설정의 완료 작업이 있으면 재사용(reused=True)
    - 동일 파일의 pending/processing 작업이 있으면 409
    - 설정 변경 시 새 작업 생성(재처리)
    """
    settings = get_settings()
    langs = languages or settings.ocr_languages

    file = db.scalar(select(UploadedFile).where(
        UploadedFile.id == file_id,
        UploadedFile.workspace_id == workspace_id,
        UploadedFile.deleted_at.is_(None)))
    if file is None:
        raise _err("파일이 존재하지 않거나 삭제되었습니다", "FILE_NOT_FOUND", 404)

    ok, err_code = ocr_available()
    if not ok:
        detail = {
            "OCR_DISABLED": "OCR 기능이 비활성화되어 있습니다",
            "OCR_ENGINE_NOT_INSTALLED": "OCR 엔진(Tesseract)이 설치되지 않았거나 경로가 잘못되었습니다",
            "OCR_LANG_MISSING": "OCR 언어팩이 없습니다(프로젝트 tessdata 디렉터리 확인)",
        }.get(err_code, "OCR을 사용할 수 없습니다")
        raise _err(detail, err_code or "OCR_UNAVAILABLE", 503)

    key = _settings_key(langs)
    done = db.scalar(select(OcrJob).where(
        OcrJob.uploaded_file_id == file.id, OcrJob.workspace_id == workspace_id,
        OcrJob.settings_key == key, OcrJob.status.in_(("completed", "partial")),
        OcrJob.deleted_at.is_(None)).order_by(OcrJob.id.desc()))
    if done is not None:
        return done, True
    active = db.scalar(select(OcrJob).where(
        OcrJob.uploaded_file_id == file.id, OcrJob.workspace_id == workspace_id,
        OcrJob.status.in_(("pending", "processing")), OcrJob.deleted_at.is_(None)))
    if active is not None:
        raise _err("동일 파일의 OCR 작업이 이미 진행 중입니다", "OCR_ALREADY_RUNNING", 409)

    job = OcrJob(workspace_id=workspace_id, uploaded_file_id=file.id, requester_id=user_id,
                 status="pending", languages=langs, settings_key=key)
    db.add(job)
    db.flush()
    write_audit(db, "ocr.request", workspace_id=workspace_id, user_id=user_id,
                entity_type="ocr_job", entity_id=job.id,
                summary={"file_id": file.id, "languages": langs})
    db.commit()
    db.refresh(job)
    return job, False


def process_job(db: Session, job: OcrJob) -> None:
    """작업 실행 — 호출자가 별도 스레드/세션에서 실행. 상태는 원자적 갱신."""
    settings = get_settings()
    now = datetime.now(timezone.utc).isoformat()
    job.status = "processing"
    job.started_at = now
    db.commit()

    file = db.get(UploadedFile, job.uploaded_file_id)
    storage = get_storage()
    start = time.monotonic()
    try:
        if file is None or file.deleted_at is not None:
            raise _err("원본 파일이 삭제되었습니다", "FILE_NOT_FOUND", 404)
        if not storage.exists(file.storage_key):
            raise _err("저장소에 원본 파일이 없습니다", "FILE_MISSING_IN_STORAGE", 500)
        data = storage.open_read(file.storage_key)

        pages, engine, version = extract_document(data, file.extension)
        elapsed_ms = int((time.monotonic() - start) * 1000)
        if elapsed_ms > settings.ocr_job_timeout_seconds * 1000:
            raise _err("문서 전체 처리 시간이 초과되었습니다", "OCR_JOB_TIMEOUT", 422)

        max_chars = settings.ocr_max_text_chars
        full = "\n\n".join(p.text for p in pages if p.text)[:max_chars]
        job.pages = [{
            "page": p.page, "method": p.method, "text": p.text[:max_chars],
            "char_count": p.char_count, "confidence": p.confidence,
            "warning": p.warning, "error": p.error, "elapsed_ms": p.elapsed_ms,
            "rotation_applied": p.rotation_applied, "rotation_method": p.rotation_method,
            "rotation_confidence": p.rotation_confidence, "original_confidence": p.original_confidence,
            "rotation_candidates": p.rotation_candidates,
        } for p in pages]
        job.full_text = full
        job.total_pages = len(pages)
        job.processed_pages = sum(1 for p in pages if not p.error)
        job.engine = engine
        job.engine_version = version
        confs = [p.confidence for p in pages if p.confidence is not None]
        job.confidence = round(sum(confs) / len(confs), 1) if confs else None
        warnings = []
        if any(p.warning and "no_text" in p.warning for p in pages):
            warnings.append("일부 페이지에서 텍스트를 찾지 못했습니다")
        if any(p.warning and "low_confidence" in p.warning for p in pages):
            warnings.append("낮은 인식 신뢰도 페이지가 있습니다 — 검토가 필요합니다")
        job.warnings = warnings

        failed = [p for p in pages if p.error]
        if not failed:
            job.status = "completed"
        elif len(failed) < len(pages):
            job.status = "partial"  # 부분 처리 — 조용히 성공 처리하지 않음
            job.error_code = "OCR_PARTIAL"
        else:
            job.status = "failed"
            job.error_code = failed[0].error
            job.error_detail = "모든 페이지 처리에 실패했습니다"
    except AppError as exc:
        job.status = "failed"
        job.error_code = exc.code
        job.error_detail = exc.detail[:450]
    except Exception as exc:  # 예상 밖 — 민감정보 미포함 코드만 기록
        job.status = "failed"
        job.error_code = "OCR_INTERNAL"
        job.error_detail = type(exc).__name__
    job.elapsed_ms = int((time.monotonic() - start) * 1000)
    job.finished_at = datetime.now(timezone.utc).isoformat()
    db.commit()


# ── 인메모리 워커(로컬 개발용) ──
_worker_thread: threading.Thread | None = None
_worker_lock = threading.Lock()
_stop = threading.Event()


def _worker_loop() -> None:
    """pending 작업을 순차 처리 — OCR_MAX_CONCURRENT_JOBS=1 기준 단일 스레드."""
    from app.db.session import SessionLocal
    while not _stop.is_set():
        job_id = None
        try:
            db = SessionLocal()
            try:
                job = db.scalar(select(OcrJob).where(OcrJob.status == "pending").order_by(OcrJob.id).limit(1))
                if job is not None:
                    job_id = job.id
            finally:
                db.close()
        except Exception:
            # DB 일시 장애 시 스레드가 죽지 않고 대기 후 재시도 — 로그만 남기고 폴링 유지
            import logging
            logging.getLogger("app.ocr.worker").exception("ocr worker poll failed — DB 상태 확인 필요")
            _stop.wait(5.0)
            continue
        if job_id is None:
            _stop.wait(0.5)
            continue
        db = SessionLocal()
        try:
            job = db.get(OcrJob, job_id)
            if job is not None and job.status == "pending":
                process_job(db, job)
        except Exception:
            db.rollback()
        finally:
            db.close()


def start_worker() -> None:
    global _worker_thread
    with _worker_lock:
        if _worker_thread is not None and _worker_thread.is_alive():
            return
        _stop.clear()
        _worker_thread = threading.Thread(target=_worker_loop, daemon=True, name="ocr-worker")
        _worker_thread.start()


def recover_interrupted(db: Session) -> int:
    """서버 시작 시 processing/pending 잔존 작업 복구 — processing은 interrupted 실패 처리."""
    stuck = db.scalars(select(OcrJob).where(OcrJob.status == "processing")).all()
    for job in stuck:
        job.status = "failed"
        job.error_code = "OCR_INTERRUPTED"
        job.error_detail = "서버 재시작으로 처리가 중단되었습니다 — 재시도 가능"
        job.finished_at = datetime.now(timezone.utc).isoformat()
    if stuck:
        db.commit()
    return len(stuck)


def retry_job(db: Session, workspace_id: int, user_id: int, job_id: int) -> OcrJob:
    job = db.scalar(select(OcrJob).where(
        OcrJob.id == job_id, OcrJob.workspace_id == workspace_id, OcrJob.deleted_at.is_(None)))
    if job is None:
        raise _err("OCR 작업을 찾을 수 없습니다", "OCR_JOB_NOT_FOUND", 404)
    if job.status not in ("failed",):
        raise _err("실패한 작업만 재시도할 수 있습니다(재처리는 파일 단위로 요청)", "OCR_RETRY_INVALID", 409)
    active = db.scalar(select(OcrJob).where(
        OcrJob.uploaded_file_id == job.uploaded_file_id, OcrJob.status.in_(("pending", "processing")),
        OcrJob.deleted_at.is_(None)))
    if active is not None:
        raise _err("동일 파일의 OCR 작업이 이미 진행 중입니다", "OCR_ALREADY_RUNNING", 409)
    job.status = "pending"
    job.error_code = None
    job.error_detail = None
    job.retry_count += 1
    db.commit()
    db.refresh(job)
    return job
