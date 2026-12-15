"""AI 문서 분석 서비스 — OCR 결과 입력, 비동기 작업, 상태 복구.

실행 구조는 OCR과 같은 로컬 개발용 인메모리 워커다. Provider는 문서 텍스트만 입력받고
DB·파일·업무 API에 접근하지 않는다. 규칙/Mock 결과는 실제 LLM 추론이 아니므로
is_real_llm=False를 강제한다.
"""
import threading
import time
from datetime import datetime, timezone

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.config import get_settings
from app.core.exceptions import AppError
from app.db.models.analysis import AiAnalysis
from app.db.models.files import UploadedFile
from app.db.models.ocr import OcrJob
from app.services.analysis_schema import DOCUMENT_TYPES, validate_analysis_result
from app.services.llm.base import PROMPT_VERSION, SCHEMA_VERSION, check_budget, get_provider, get_provider_by_name
from app.services.llm.resources import llm_resources

ACTIVE_STATUSES = ("pending", "processing")
SUCCESS_STATUSES = ("completed", "review")


def _err(detail: str, code: str, status: int = 422) -> AppError:
    return AppError(detail=detail, code=code, status_code=status)


def _lock_for_update(db: Session, stmt):
    """지원 DB에서만 행 잠금 적용 — SQLite는 단일 쓰기 트랜잭션으로 직렬화된다."""
    if db.bind is not None and db.bind.dialect.name != "sqlite":
        return stmt.with_for_update()
    return stmt


def _analysis_key(ocr_job: OcrJob, provider) -> str:
    """재사용 키 — OCR 결과·Provider·모델·프롬프트·스키마가 모두 같을 때만 재사용."""
    model = provider.model or "unknown"
    version = provider.model_version or "0"
    key = (
        f"ocr:{ocr_job.id}|provider:{provider.name}|model:{model}|mv:{version}"
        f"|pv:{PROMPT_VERSION}|sv:{SCHEMA_VERSION}"
    )
    return key[:200]


def _current_provider():
    provider = get_provider()
    if provider.name == "gemini":
        # 문서 OCR 원문은 실제 기업 기밀 — 외부 AI로 전송하지 않고 내부 rules 분석으로 강제
        provider = get_provider_by_name("rules")
    ok, reason = provider.available()
    if not ok:
        raise _err(reason or "선택된 LLM Provider를 사용할 수 없습니다", "LLM_PROVIDER_UNAVAILABLE", 503)
    return provider


def request_analysis(db: Session, workspace_id: int, user_id: int, ocr_job_id: int) -> tuple[AiAnalysis, bool]:
    """분석 요청 — (analysis, reused).

    - 완료/검토 상태의 동일 분석 키는 재사용
    - 동일 파일의 활성 분석이 있으면 409
    - OCR completed/partial만 입력으로 허용(failed·interrupted 제외)
    - 삭제된 원본 파일은 분석하지 않음
    """
    ocr_job = db.scalar(_lock_for_update(db, select(OcrJob).where(
        OcrJob.id == ocr_job_id,
        OcrJob.workspace_id == workspace_id,
        OcrJob.deleted_at.is_(None),
    )))
    if ocr_job is None:
        raise _err("OCR 작업을 찾을 수 없습니다", "OCR_JOB_NOT_FOUND", 404)
    if ocr_job.status in ("pending", "processing"):
        raise _err("OCR 작업이 아직 완료되지 않았습니다", "OCR_NOT_COMPLETED", 409)
    if ocr_job.status not in ("completed", "partial"):
        raise _err("실패한 OCR 결과는 분석할 수 없습니다. OCR 재시도 후 요청해주세요", "OCR_RESULT_UNAVAILABLE", 422)

    file = db.scalar(_lock_for_update(db, select(UploadedFile).where(
        UploadedFile.id == ocr_job.uploaded_file_id,
        UploadedFile.workspace_id == workspace_id,
        UploadedFile.deleted_at.is_(None),
    )))
    if file is None:
        raise _err("원본 파일이 삭제되어 분석할 수 없습니다", "FILE_DELETED", 409)

    provider = _current_provider()
    check_budget(db)

    # 입력 토큰 상한은 Provider 호출 전에 적용 — 외부 API 과금·자원 남용 방어
    estimated_input = len(ocr_job.full_text or "") // 4
    max_input = get_settings().llm_max_input_tokens
    if estimated_input > max_input:
        raise _err(
            f"분석 입력이 토큰 상한({max_input})을 초과했습니다",
            "LLM_INPUT_TOKEN_LIMIT", 422,
        )

    key = _analysis_key(ocr_job, provider)

    # 삭제 요청과의 경합 방지: 참조 조회~분석 생성까지 파일 단위로 직렬화하고,
    # 잠금 획득 후 파일 삭제 여부를 다시 확인한다(TOCTOU 완화).
    from app.services.file_locks import file_reference_lock
    with file_reference_lock(file.id):
        file = db.scalar(select(UploadedFile).where(
            UploadedFile.id == ocr_job.uploaded_file_id,
            UploadedFile.workspace_id == workspace_id,
            UploadedFile.deleted_at.is_(None),
        ))
        if file is None:
            raise _err("원본 파일이 삭제되어 분석할 수 없습니다", "FILE_DELETED", 409)

        done = db.scalar(select(AiAnalysis).where(
            AiAnalysis.uploaded_file_id == file.id,
            AiAnalysis.workspace_id == workspace_id,
            AiAnalysis.analysis_key == key,
            AiAnalysis.status.in_(SUCCESS_STATUSES),
            AiAnalysis.deleted_at.is_(None),
        ).order_by(AiAnalysis.id.desc()))
        if done is not None:
            return done, True

        active = db.scalar(select(AiAnalysis).where(
            AiAnalysis.uploaded_file_id == file.id,
            AiAnalysis.workspace_id == workspace_id,
            AiAnalysis.status.in_(ACTIVE_STATUSES),
            AiAnalysis.deleted_at.is_(None),
        ))
        if active is not None:
            raise _err("동일 파일의 AI 분석 작업이 이미 진행 중입니다", "ANALYSIS_ALREADY_RUNNING", 409)

        analysis = AiAnalysis(
            workspace_id=workspace_id,
            uploaded_file_id=file.id,
            ocr_job_id=ocr_job.id,
            requester_id=user_id,
            status="pending",
            provider=provider.name,
            model=provider.model or "",
            model_version=provider.model_version or "",
            prompt_version=PROMPT_VERSION,
            schema_version=SCHEMA_VERSION,
            is_real_llm=False,  # 실행 결과 저장 시 Provider 결과를 다시 검증해 갱신
            analysis_key=key,
        )
        try:
            db.add(analysis)
            db.flush()
            write_audit(db, "analysis.request", workspace_id=workspace_id, user_id=user_id,
                        entity_type="ai_analysis", entity_id=analysis.id,
                        summary={"ocr_job_id": ocr_job.id, "file_id": file.id, "provider": provider.name})
            db.commit()
        except IntegrityError as exc:
            db.rollback()
            # 동시 요청이 먼저 등록된 경우 — 기존 활성 작업 기준으로 명확히 거부
            active = db.scalar(select(AiAnalysis).where(
                AiAnalysis.uploaded_file_id == file.id,
                AiAnalysis.workspace_id == workspace_id,
                AiAnalysis.status.in_(ACTIVE_STATUSES),
                AiAnalysis.deleted_at.is_(None),
            ))
            if active is not None:
                raise _err("동일 파일의 AI 분석 작업이 이미 진행 중입니다", "ANALYSIS_ALREADY_RUNNING", 409) from exc
            raise
    db.refresh(analysis)
    return analysis, False


def _claim_pending(db: Session, analysis_id: int) -> bool:
    """pending→processing 원자적 상태 전이. 다른 실행기가 선점하면 False."""
    result = db.execute(update(AiAnalysis).where(
        AiAnalysis.id == analysis_id,
        AiAnalysis.status == "pending",
    ).values(status="processing"))
    db.commit()
    return result.rowcount == 1


def _finish_failure(db: Session, analysis: AiAnalysis, code: str, detail: str, started: float) -> None:
    analysis.status = "failed"
    analysis.error_code = code[:40]
    analysis.error_detail = detail[:450]
    analysis.elapsed_ms = int((time.monotonic() - started) * 1000)
    analysis.finished_at = datetime.now(timezone.utc).isoformat()
    db.commit()


def process_analysis(db: Session, analysis: AiAnalysis) -> None:
    """분석 실행 — 호출자가 별도 스레드/세션에서 실행. 상태 전이는 원자적으로 선점한다."""
    settings = get_settings()
    started = time.monotonic()
    if not _claim_pending(db, analysis.id):
        return
    db.refresh(analysis)

    try:
        ocr_job = db.get(OcrJob, analysis.ocr_job_id)
        file = db.get(UploadedFile, analysis.uploaded_file_id)
        if ocr_job is None or ocr_job.deleted_at is not None or ocr_job.status not in ("completed", "partial"):
            raise _err("분석에 사용할 OCR 결과가 없거나 삭제되었습니다", "OCR_RESULT_UNAVAILABLE", 422)
        if file is None or file.deleted_at is not None:
            raise _err("원본 파일이 삭제되어 분석을 중단했습니다", "FILE_DELETED", 409)

        provider = get_provider_by_name(analysis.provider)
        ok, reason = provider.available()
        if not ok:
            raise _err(reason or "LLM Provider를 사용할 수 없습니다", "LLM_PROVIDER_UNAVAILABLE", 503)
        check_budget(db)

        text = ocr_job.full_text or ""
        estimated_input = len(text) // 4
        if estimated_input > settings.llm_max_input_tokens:
            raise _err("분석 입력이 토큰 상한을 초과했습니다", "LLM_INPUT_TOKEN_LIMIT", 422)

        with llm_resources.inference_slot():
            result = provider.analyze(text, ocr_job.pages or [])
        elapsed_after_provider = int((time.monotonic() - started) * 1000)
        if elapsed_after_provider > settings.llm_timeout_seconds * 1000:
            raise _err("AI 분석 처리 시간이 초과되었습니다", "ANALYSIS_TIMEOUT", 422)
        if result.output_tokens is not None and result.output_tokens > settings.llm_max_output_tokens:
            raise _err("AI 분석 출력이 토큰 상한을 초과했습니다", "LLM_OUTPUT_TOKEN_LIMIT", 422)

        validation = validate_analysis_result(result, text)
        if validation["fatal"]:
            raise _err("; ".join(validation["fatal"]), "ANALYSIS_SCHEMA_INVALID", 422)

        warnings = validation["warnings"][:100]
        needs_review = bool(validation["needs_review"])
        # 규칙/Mock은 실제 LLM으로 표시할 수 없다. 향후 외부 Provider만 True 가능.
        is_real = bool(result.is_real_llm) and provider.name not in ("rules", "mock")

        analysis.doc_type = result.doc_type
        analysis.doc_type_candidates = [x for x in result.doc_type_candidates if x in DOCUMENT_TYPES]
        analysis.extracted = validation["extracted"]
        analysis.evidence = validation["evidence"]
        analysis.warnings = warnings
        analysis.needs_review = needs_review
        analysis.review_reason = (warnings[0][:280] if warnings else "Provider가 검토 필요로 표시했습니다") if needs_review else None
        analysis.input_tokens = result.input_tokens if isinstance(result.input_tokens, int) else estimated_input
        analysis.output_tokens = result.output_tokens if isinstance(result.output_tokens, int) else None
        analysis.cost_krw = result.cost_krw
        analysis.cost_estimated = bool(result.cost_estimated) if result.cost_krw is not None else False
        analysis.is_real_llm = is_real
        analysis.elapsed_ms = result.elapsed_ms or elapsed_after_provider
        analysis.status = "review" if needs_review else "completed"
        analysis.error_code = None
        analysis.error_detail = None
    except AppError as exc:
        _finish_failure(db, analysis, exc.code, exc.detail, started)
        return
    except Exception as exc:  # 예상 밖 — 내부 문서 내용·민감정보는 기록하지 않음
        _finish_failure(db, analysis, "ANALYSIS_INTERNAL", type(exc).__name__, started)
        return

    analysis.finished_at = datetime.now(timezone.utc).isoformat()
    db.commit()


def retry_analysis(db: Session, workspace_id: int, user_id: int, analysis_id: int) -> AiAnalysis:
    """실패 작업 재시도 — failed→pending 전이를 조건부 UPDATE로 원자적으로 수행."""
    existing = db.scalar(select(AiAnalysis).where(
        AiAnalysis.id == analysis_id,
        AiAnalysis.workspace_id == workspace_id,
        AiAnalysis.deleted_at.is_(None),
    ))
    if existing is None:
        raise _err("AI 분석 작업을 찾을 수 없습니다", "ANALYSIS_NOT_FOUND", 404)
    if existing.status != "failed":
        raise _err("실패한 분석 작업만 재시도할 수 있습니다", "ANALYSIS_RETRY_INVALID", 409)
    active = db.scalar(select(AiAnalysis).where(
        AiAnalysis.uploaded_file_id == existing.uploaded_file_id,
        AiAnalysis.workspace_id == workspace_id,
        AiAnalysis.status.in_(ACTIVE_STATUSES),
        AiAnalysis.deleted_at.is_(None),
    ))
    if active is not None:
        raise _err("동일 파일의 AI 분석 작업이 이미 진행 중입니다", "ANALYSIS_ALREADY_RUNNING", 409)

    result = db.execute(update(AiAnalysis).where(
        AiAnalysis.id == analysis_id,
        AiAnalysis.status == "failed",
    ).values(
        status="pending",
        error_code=None,
        error_detail=None,
        retry_count=AiAnalysis.retry_count + 1,
        finished_at=None,
    ))
    if result.rowcount != 1:
        db.rollback()
        raise _err("다른 요청이 먼저 재시도했습니다", "ANALYSIS_ALREADY_RUNNING", 409)
    write_audit(db, "analysis.retry", workspace_id=workspace_id, user_id=user_id,
                entity_type="ai_analysis", entity_id=analysis_id, summary={})
    db.commit()
    db.refresh(existing)
    return existing


# ── 인메모리 워커(로컬 개발용) ──
_worker_thread: threading.Thread | None = None
_worker_lock = threading.Lock()
_stop = threading.Event()


def _worker_loop() -> None:
    """pending 분석을 순차 처리 — 로컬 개발 기본 동시 1개."""
    from app.db.session import SessionLocal
    while not _stop.is_set():
        analysis_id = None
        try:
            db = SessionLocal()
            try:
                row = db.scalar(select(AiAnalysis).where(
                    AiAnalysis.status == "pending").order_by(AiAnalysis.id).limit(1))
                if row is not None:
                    analysis_id = row.id
            finally:
                db.close()
        except Exception:
            # DB 일시 장애 시 스레드가 죽지 않고 대기 후 재시도 — 로그만 남기고 폴링 유지
            import logging
            logging.getLogger("app.analysis.worker").exception("analysis worker poll failed — DB 상태 확인 필요")
            _stop.wait(5.0)
            continue
        if analysis_id is None:
            _stop.wait(0.5)
            continue
        db = SessionLocal()
        try:
            analysis = db.get(AiAnalysis, analysis_id)
            if analysis is not None and analysis.status == "pending":
                process_analysis(db, analysis)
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
        _worker_thread = threading.Thread(target=_worker_loop, daemon=True, name="analysis-worker")
        _worker_thread.start()


def recover_interrupted(db: Session) -> int:
    """서버 재시작 시 processing 잔존 작업을 interrupted 실패로 표시. pending은 워커가 재개."""
    stuck = db.scalars(select(AiAnalysis).where(AiAnalysis.status == "processing")).all()
    for analysis in stuck:
        analysis.status = "failed"
        analysis.error_code = "ANALYSIS_INTERRUPTED"
        analysis.error_detail = "서버 재시작으로 처리가 중단되었습니다 — 재시도 가능"
        analysis.finished_at = datetime.now(timezone.utc).isoformat()
    if stuck:
        db.commit()
    return len(stuck)


def provider_status() -> dict:
    """Provider 상태 — API 키·내부 설정값은 절대 노출하지 않는다."""
    settings = get_settings()
    try:
        provider = get_provider()
        ok, reason = provider.available()
        return {
            "provider": provider.name,
            "model": provider.model,
            "model_version": provider.model_version,
            "available": ok,
            "unavailable_reason": reason,
            "is_real_llm": provider.name not in ("rules", "mock"),
            "external_enabled": settings.llm_external_enabled,
            "monthly_budget_krw": settings.llm_monthly_budget_krw,
            "max_input_tokens": settings.llm_max_input_tokens,
            "max_output_tokens": settings.llm_max_output_tokens,
            "prompt_version": PROMPT_VERSION,
            "schema_version": SCHEMA_VERSION,
        }
    except AppError as exc:
        return {
            "provider": settings.llm_provider or "rules",
            "model": "",
            "model_version": "",
            "available": False,
            "unavailable_reason": exc.detail,
            "is_real_llm": False,
            "external_enabled": settings.llm_external_enabled,
            "monthly_budget_krw": settings.llm_monthly_budget_krw,
            "max_input_tokens": settings.llm_max_input_tokens,
            "max_output_tokens": settings.llm_max_output_tokens,
            "prompt_version": PROMPT_VERSION,
            "schema_version": SCHEMA_VERSION,
        }
