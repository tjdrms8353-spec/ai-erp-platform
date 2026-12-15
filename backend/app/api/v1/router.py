"""v1 라우터 등록부.

리소스별 라우터(auth, workspaces, b2b/, b2c/, documents, files, ai, dashboard)는
각 단계에서 이 파일에 추가한다. 공유 파일 변경 최소화를 위해 등록만 한 곳에서 관리.
"""
from fastapi import APIRouter

from app.api.v1 import reviews  # noqa: F401
from app.api.v1 import analysis, assistant, auth, b2b, b2c, demo, files, health, invites, mapping, notifications, ocr, workspaces

api_router = APIRouter(prefix="/api/v1")
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(demo.router)
api_router.include_router(workspaces.router)
api_router.include_router(invites.router)
api_router.include_router(b2b.router)
api_router.include_router(b2c.router)
api_router.include_router(files.router)
api_router.include_router(ocr.router)
api_router.include_router(analysis.router)
api_router.include_router(mapping.router)
api_router.include_router(notifications.router)
api_router.include_router(reviews.router)
api_router.include_router(assistant.router)
