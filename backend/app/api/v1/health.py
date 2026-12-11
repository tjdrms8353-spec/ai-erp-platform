"""헬스체크 API.

- /health: 애플리케이션 실행 상태만 확인 (DB 미포함)
- /health/db: 데이터베이스 연결 상태 별도 확인.
  연결 실패·미설정 시 정상으로 표시하지 않는다.
  접속 주소·비밀번호 등 민감정보는 응답에 포함하지 않는다.
"""
from fastapi import APIRouter

from app.core.config import get_settings
from app.db.session import check_db_connection, engine

router = APIRouter(tags=["health"])


@router.get("/health")
async def health() -> dict:
    settings = get_settings()
    return {
        "status": "ok",
        "app": settings.app_name,
        "env": settings.app_env,
    }


@router.get("/health/db")
async def health_db() -> dict:
    settings = get_settings()
    connected = check_db_connection(engine)
    return {
        "status": "ok" if connected else "error",
        "db": "connected" if connected else "disconnected",
        "db_kind": settings.db_kind,  # sqlite | mysql — 민감정보 미포함
        "app": settings.app_name,
        "env": settings.app_env,
    }
