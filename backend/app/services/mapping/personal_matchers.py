"""개인 계좌·카테고리 후보 매칭 — PERSONAL 워크스페이스 전용.

- 민감 금융정보(카드번호 등)는 수집하지 않음
- 잔액·부채에는 어떤 변경도 없음
- 새 카테고리 자동 생성 금지, 시스템 분류 보호 유지
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.b2c.account import PersonalAccount, PersonalCategory


def match_account(db: Session, workspace_id: int, payment_method: str | None) -> dict:
    """계좌 후보 — 결제수단 힌트로 유형을 좁히되 복수 후보는 사용자 선택.

    카드라고 적혀 있어도 카드 계좌가 여러 개면 임의 선택하지 않는다.
    """
    accounts = list(db.scalars(select(PersonalAccount).where(
        PersonalAccount.workspace_id == workspace_id,
    )).all())
    active = [a for a in accounts if a.is_active]
    inactive = [a for a in accounts if not a.is_active]

    def info(a: PersonalAccount) -> dict:
        return {"id": a.id, "name": a.name, "type": a.type, "is_active": a.is_active}

    hint = None
    text = (payment_method or "").lower()
    if any(k in text for k in ("카드", "card", "신용", "체크")):
        hint = "card"
    elif any(k in text for k in ("현금", "cash")):
        hint = "cash"
    elif any(k in text for k in ("계좌", "이체", "bank", "통장")):
        hint = "bank"

    result = {
        "status": "select_required", "matched": None, "candidates": [], "inactive_excluded": [],
        "extracted_payment_method": payment_method, "payment_hint": hint,
        "review_required": True, "reasons": [],
    }
    result["inactive_excluded"] = [info(a) for a in inactive]
    if inactive:
        result["reasons"].append("비활성 계좌는 후보에서 제외했습니다")

    pool = [a for a in active if a.type == hint] if hint else active
    result["candidates"] = [info(a) for a in pool]
    if not pool:
        if hint:
            result["reasons"].append(f"결제수단({payment_method})에 맞는 활성 {hint} 계좌가 없습니다 — 계좌 선택이 필요합니다")
        else:
            result["reasons"].append("활성 계좌가 없습니다 — 계좌 등록이 필요합니다(자동 생성되지 않습니다)")
        return result
    if len(pool) == 1:
        result["matched"] = info(pool[0])
        result["status"] = "review"
        if hint:
            result["reasons"].append("결제수단과 일치하는 계좌가 하나입니다 — 사용자 확인 후 확정하세요")
        else:
            result["reasons"].append("결제수단 정보가 없습니다 — 계좌를 확인해주세요")
        return result
    result["reasons"].append(
        f"{'결제수단과 일치하는 ' if hint else ''}계좌가 {len(pool)}개입니다 — 임의 선택하지 않으므로 사용자 선택이 필요합니다")
    return result


def match_personal_category(db: Session, workspace_id: int, vendor_name: str | None,
                            items: list, txn_type: str = "expense") -> dict:
    """카테고리 후보 — 상호·품목 키워드 기반 추천(정답 확정 아님).

    유형(income/expense) 불일치는 후보에서 제외하고 별도 기록한다.
    """
    cats = list(db.scalars(select(PersonalCategory).where(
        (PersonalCategory.workspace_id == workspace_id) | (PersonalCategory.workspace_id.is_(None)),
        PersonalCategory.is_active.is_(True),
    )).all())
    typed = [c for c in cats if c.type == txn_type]

    KEYWORDS = {
        "식비": ("식당", "마트", "음식", "커피", "카페", "베이커리", "치킨", "분식", "레스토랑", "김밥", "편의점"),
        "교통비": ("주유", "택시", "버스", "지하철", "철도", "ktx", "주차", "통행"),
        "통신비": ("통신", "skt", "kt", "lgu", "휴대폰", "인터넷"),
        "주거비": ("관리비", "월세", "전세", "임대"),
        "의료비": ("병원", "약국", "의원", "치과", "한의원"),
        "교육비": ("학원", "서적", "교재", "강의"),
        "생활용품": ("다이소", "생활", "잡화"),
    }
    text = " ".join(filter(None, [vendor_name or ""] + [
        (i or {}).get("name") or "" for i in (items or [])])).lower()

    def info(c: PersonalCategory, suggested: bool) -> dict:
        return {"id": c.id, "name": c.name, "type": c.type, "is_system": c.is_system, "suggested": suggested}

    result = {
        "status": "select_required", "matched": None, "candidates": [], "excluded_type_mismatch": [],
        "review_required": True, "reasons": [],
    }
    result["excluded_type_mismatch"] = [
        {"id": c.id, "name": c.name, "type": c.type} for c in cats if c.type != txn_type
    ]

    suggested = [c for c in typed if any(k in text for k in KEYWORDS.get(c.name, ()))]
    if suggested:
        result["candidates"] = [info(c, True) for c in suggested] + \
            [info(c, False) for c in typed if c not in suggested]
        if len(suggested) == 1:
            result["matched"] = info(suggested[0], True)
            result["status"] = "review"
            result["reasons"].append("상호·품목 기반 추천 분류입니다 — 사용자 확인이 필요합니다(정답 확정 아님)")
        else:
            result["reasons"].append("추천 분류가 여러 개입니다 — 사용자 선택이 필요합니다")
    else:
        result["candidates"] = [info(c, False) for c in typed]
        result["reasons"].append("추천할 분류를 찾지 못했습니다 — 사용자 선택이 필요합니다")
    return result
