"""FastAPI 애플리케이션 진입점."""
from app.api.v1 import integration as erp_integration
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_router
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging

settings = get_settings()
setup_logging()

app = FastAPI(
    title=settings.app_name,
    version="0.1.0",
    docs_url="/docs",
    redoc_url="/redoc",
    openapi_url="/openapi.json",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

register_exception_handlers(app)
app.include_router(erp_integration.router)
app.include_router(api_router)


# OCR/AI 분석 워커 시작 및 중단 작업 복구 — 인메모리 워커, 서버 재시작 시 processing은 interrupted 처리
@app.on_event("startup")
def _job_startup() -> None:
    import sys
    if "pytest" in sys.modules:
        return  # 테스트 환경 — 워커가 실제 dev.db를 만지지 않도록 비활성(테스트는 동기 처리)
    from app.db.session import SessionLocal
    from app.services import analysis as analysis_svc
    from app.services.ocr.jobs import recover_interrupted as recover_ocr
    from app.services.ocr.jobs import start_worker as start_ocr_worker
    from app.services.assistant.execution import recover_interrupted_executions

    # DB 복구 작업이 실패해도 서버 기동 자체는 유지한다 — 운영 환경에서 DB 일시 장애 시
    # 배포 전체가 실패하는 것을 방지. 실패 원인은 로그에 명확히 기록하고 /health/db가
    # disconnected를 반환하므로 상태 은폐가 아니다.
    import logging
    log = logging.getLogger("app.startup")
    # 운영 모드 sqlite 자동 전환 금지 — DB_HOST 미설정은 설정 오류이므로 원인을 명확히 남기고 기동 실패
    if settings.app_env.lower() == "production" and settings.db_kind != "mysql":
        log.critical("production인데 DB_HOST 미설정 — sqlite로 실행되면 데이터가 유실됩니다. "
                     "Render 환경변수 DB_HOST/DB_NAME/DB_USER/DB_PASSWORD/DB_SSL_CA를 설정하세요.")
        raise RuntimeError("production requires TiDB/MySQL settings (DB_HOST ...) — sqlite fallback forbidden")
    try:
        db = SessionLocal()
        try:
            recover_ocr(db)
            analysis_svc.recover_interrupted(db)
            recover_interrupted_executions(db)
            db.commit()
        finally:
            db.close()
    except Exception as exc:
        log.error("startup recovery failed — DB 연결/스키마 상태 확인 필요: %s: %s",
                  type(exc).__name__, exc)
    start_ocr_worker()
    analysis_svc.start_worker()
