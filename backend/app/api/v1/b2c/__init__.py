"""B2C 개인 관리 라우터 — PERSONAL 워크스페이스 전용.

모듈 레지스트리에서 accounts/transactions/documents/schedules/todos는 PERSONAL_ONLY라
기업·개인사업자 워크스페이스는 require_module 단계에서 403 차단된다.
"""
from fastapi import APIRouter

from app.api.v1.b2c import accounts, analytics, categories, documents, schedules, todos, transactions

router = APIRouter()
router.include_router(accounts.router)
router.include_router(categories.router)
router.include_router(transactions.router)
router.include_router(analytics.router)
router.include_router(schedules.router)
router.include_router(todos.router)
router.include_router(documents.router)
