"""모듈 레지스트리 — 워크스페이스 유형별 활성화 가능 모듈 정의.

- PERSONAL 워크스페이스: B2C(개인 관리) 모듈만 활성화 가능
- SOLE_PROPRIETOR / COMPANY: B2B(ERP) 모듈만 활성화 가능
- ai_assistant는 모든 유형 공통

프론트엔드 동적 메뉴(C-4)와 1:1 대응한다.
"""
from app.db.models.core import WorkspaceType

PERSONAL_ONLY = {WorkspaceType.PERSONAL.value}
BUSINESS_ONLY = {WorkspaceType.SOLE_PROPRIETOR.value, WorkspaceType.COMPANY.value}
ALL_TYPES = PERSONAL_ONLY | BUSINESS_ONLY

MODULE_REGISTRY: dict[str, dict] = {
    # ── B2C (개인) ──────────────────────────────
    "accounts": {"label": "계좌", "types": PERSONAL_ONLY},
    "transactions": {"label": "수입·지출", "types": PERSONAL_ONLY},
    "documents": {"label": "문서함", "types": PERSONAL_ONLY},
    "schedules": {"label": "일정", "types": PERSONAL_ONLY},
    "todos": {"label": "할 일", "types": PERSONAL_ONLY},
    # ── B2B (개인사업자·기업) ────────────────────
    "customers": {"label": "거래처", "types": BUSINESS_ONLY},
    "products": {"label": "상품", "types": BUSINESS_ONLY},
    "inventory": {"label": "재고", "types": BUSINESS_ONLY},
    "sales": {"label": "매출", "types": BUSINESS_ONLY},
    "purchases": {"label": "매입", "types": BUSINESS_ONLY},
    "expenses": {"label": "경비", "types": BUSINESS_ONLY},
    # ── 공통 ────────────────────────────────────
    "files": {"label": "파일", "types": ALL_TYPES},
    "ai_assistant": {"label": "AI 비서", "types": ALL_TYPES},
}


def modules_for_type(workspace_type: str) -> dict[str, dict]:
    """해당 워크스페이스 유형에서 사용 가능한 모듈만 반환."""
    return {
        code: m for code, m in MODULE_REGISTRY.items() if workspace_type in m["types"]
    }
