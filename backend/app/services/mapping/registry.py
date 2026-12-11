"""target_registry — 등록 가능한 업무 대상의 서버 측 허용 목록(화이트리스트).

보안 원칙:
- AI·사용자 입력은 target '코드'만 선택할 수 있고, 테이블명·SQL·함수 경로·Python 코드는 지정 불가
- 각 대상의 입력 스키마·허용 필드·필수 필드·권한·모듈은 서버 코드에만 존재
- 실제 등록 실행 함수는 4단계-5에서 연결 — 이번 단계는 후보 생성·검증만 수행
"""
from app.db.models.core import WorkspaceType

BUSINESS_TYPES = [WorkspaceType.SOLE_PROPRIETOR.value, WorkspaceType.COMPANY.value]
PERSONAL_TYPES = [WorkspaceType.PERSONAL.value]

# sv1 핵심 필드 → 각 대상의 업무 입력 필드 매핑은 document_types.field_mapping이 아니라
# 여기 코드에 고정한다(사용자 설정은 후속 단계에서 '허용 범위 내' 재배치만 허용).
TARGET_REGISTRY: dict[str, dict] = {
    "b2b_expense": {
        "label": "B2B 경비 등록 후보",
        "doc_types": ["receipt"],
        "workspace_types": BUSINESS_TYPES,
        "module": "expenses",
        "min_role": "member",
        "supported": True,
        "unsupported_reason": None,
        # 업무 입력 스키마 — Expense 모델 기준. 이 외 필드는 저장하지 않음
        "input_fields": {
            "expense_date": {"type": "date", "required": True, "source": "doc_date"},
            "payee": {"type": "string", "required": False, "source": "vendor_name"},
            "amount": {"type": "amount", "required": True, "source": "total_amount"},
            "customer_id": {"type": "ref:customer", "required": False, "source": "_customer_match"},
            "category_id": {"type": "ref:expense_category", "required": True, "source": "_expense_category"},
            "payment_method": {"type": "string", "required": False, "source": "payment_method"},
            "memo": {"type": "string", "required": False, "source": "_generated"},
        },
    },
    "b2b_purchase_draft": {
        "label": "B2B 매입 발주 초안 후보",
        "doc_types": ["purchase_order", "statement", "tax_invoice"],
        "workspace_types": BUSINESS_TYPES,
        "module": "purchases",
        "min_role": "member",
        "supported": True,
        "unsupported_reason": None,
        "input_fields": {
            "customer_id": {"type": "ref:customer", "required": True, "source": "_customer_match"},
            "doc_no": {"type": "string", "required": True, "source": "doc_number"},
            "order_date": {"type": "date", "required": False, "source": "doc_date"},
            "supply_amount": {"type": "amount", "required": True, "source": "supply_amount"},
            "tax_amount": {"type": "amount", "required": False, "source": "tax_amount"},
            "total_amount": {"type": "amount", "required": True, "source": "total_amount"},
            "items": {"type": "items", "required": True, "source": "items"},
        },
    },
    "b2b_sale_quote_draft": {
        "label": "B2B 매출 견적 초안 후보",
        "doc_types": ["quote", "statement", "tax_invoice"],
        "workspace_types": BUSINESS_TYPES,
        "module": "sales",
        "min_role": "member",
        "supported": True,
        "unsupported_reason": None,
        "input_fields": {
            "customer_id": {"type": "ref:customer", "required": True, "source": "_customer_match"},
            "doc_no": {"type": "string", "required": True, "source": "doc_number"},
            "issue_date": {"type": "date", "required": False, "source": "doc_date"},
            "supply_amount": {"type": "amount", "required": True, "source": "supply_amount"},
            "tax_amount": {"type": "amount", "required": False, "source": "tax_amount"},
            "total_amount": {"type": "amount", "required": True, "source": "total_amount"},
            "items": {"type": "items", "required": True, "source": "items"},
        },
    },
    "b2b_purchase_receipt_candidate": {
        "label": "B2B 기존 발주 입고 후보",
        "doc_types": ["receiving_report"],
        "workspace_types": BUSINESS_TYPES,
        "module": "purchases",
        "min_role": "member",
        "supported": True,
        "unsupported_reason": None,
        "input_fields": {
            "purchase_id": {"type": "ref:purchase", "required": True, "source": "_purchase_match"},
            "received_date": {"type": "date", "required": True, "source": "doc_date"},
            "items": {"type": "receipt_items", "required": True, "source": "items"},
        },
    },
    "b2c_transaction": {
        "label": "B2C 개인 수입·지출 후보",
        "doc_types": ["receipt"],
        "workspace_types": PERSONAL_TYPES,
        "module": "transactions",
        "min_role": "member",
        "supported": True,
        "unsupported_reason": None,
        "input_fields": {
            "txn_date": {"type": "date", "required": True, "source": "doc_date"},
            "type": {"type": "string", "required": True, "source": "_fixed:expense"},  # 영수증=지출
            "amount": {"type": "amount", "required": True, "source": "total_amount"},
            "account_id": {"type": "ref:account", "required": True, "source": "_account_match"},
            "category_id": {"type": "ref:personal_category", "required": False, "source": "_category_match"},
            "payment_method": {"type": "string", "required": False, "source": "payment_method"},
            "memo": {"type": "string", "required": False, "source": "vendor_name"},
        },
    },
    "b2c_document": {
        "label": "B2C 개인 문서함 보관 후보",
        "doc_types": ["general", "contract", "unknown", "receipt", "statement"],
        "workspace_types": PERSONAL_TYPES,
        "module": "documents",
        "min_role": "member",
        "supported": True,
        "unsupported_reason": None,
        "input_fields": {
            "title": {"type": "string", "required": True, "source": "_filename"},
            "file_id": {"type": "ref:file", "required": True, "source": "_file"},
            "doc_category": {"type": "string", "required": False, "source": "doc_type"},
            "doc_date": {"type": "date", "required": False, "source": "doc_date"},
            "description": {"type": "string", "required": False, "source": "_generated"},
            "tags": {"type": "list:string", "required": False, "source": "_generated"},
        },
    },
    # 기업 문서함 등 미구현 업무는 지원 대상으로 표시하지 않는다 — 등록하지 않음(설계 지시)
}

# 문서 유형별 기본 대상 — 실제 적용은 워크스페이스 유형·방향 판단 후 결정
DOC_TYPE_TARGETS: dict[str, dict] = {
    "receipt": {
        "business": ["b2b_expense"],
        "personal": ["b2c_transaction"],
    },
    "purchase_order": {"business": ["b2b_purchase_draft"], "personal": ["b2c_document"]},
    "statement": {"business": ["b2b_purchase_draft", "b2b_sale_quote_draft"], "personal": ["b2c_document"]},
    "quote": {"business": ["b2b_sale_quote_draft"], "personal": ["b2c_document"]},
    "tax_invoice": {"business": ["b2b_purchase_draft", "b2b_sale_quote_draft"], "personal": ["b2c_document"]},
    "receiving_report": {"business": ["b2b_purchase_receipt_candidate"], "personal": ["b2c_document"]},
    "contract": {"business": [], "personal": ["b2c_document"]},  # 기업 계약 관리 미구현 — 보관 후보 없음
    "general": {"business": [], "personal": ["b2c_document"]},
    "unknown": {"business": [], "personal": ["b2c_document"]},
}


def get_target(code: str) -> dict | None:
    return TARGET_REGISTRY.get((code or "").strip())


def targets_for(doc_type: str, workspace_type: str) -> list[dict]:
    """문서 유형·워크스페이스 유형에 적용 가능한 대상 목록(지원 여부 포함)."""
    scope = "personal" if workspace_type in PERSONAL_TYPES else "business"
    codes = (DOC_TYPE_TARGETS.get(doc_type) or {}).get(scope) or []
    out = []
    for code in codes:
        target = TARGET_REGISTRY[code]
        if workspace_type in target["workspace_types"] and target["supported"]:
            out.append({"code": code, **target})
    return out
