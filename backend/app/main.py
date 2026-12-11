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

    db = SessionLocal()
    try:
        recover_ocr(db)
        analysis_svc.recover_interrupted(db)
        recover_interrupted_executions(db)
        db.commit()
    finally:
        db.close()
    start_ocr_worker()
    analysis_svc.start_worker()
