"""거래처·상품 매칭 — 결정적 서버 규칙(LLM 호출 없음).

원칙:
- 유사도 점수는 '정답 확률'이 아니라 후보 정렬용 휴리스틱 점수로만 사용
- 모호한 경우 자동 확정하지 않고 review(사용자 확인 필요) 상태로 반환
- 자동 생성 금지 — 매칭 실패 시 '신규 등록 필요' 상태만 반환
- 다른 워크스페이스 데이터는 절대 조회하지 않음
"""
import re
from difflib import SequenceMatcher

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.b2b.customer import Customer
from app.db.models.b2b.product import Product

METHODS = ("bizno_exact", "name_exact", "name_normalized", "name_similar", "no_match", "ambiguous")


def _norm_bizno(value: str | None) -> str | None:
    if not value:
        return None
    digits = re.sub(r"\D", "", value)
    return digits if len(digits) == 10 else None


def _norm_name(value: str | None) -> str:
    """OCR 공백 잡음·법인 표기를 제거한 비교용 정규화(원문은 별도 보존)."""
    if not value:
        return ""
    text = re.sub(r"[\s·\-_.(),]", "", value)
    for token in ("주식회사", "㈜", "(주)"):
        text = text.replace(token, "")
    return text.strip().lower()


def _similarity(a: str, b: str) -> float:
    """0.0~1.0 유사도 — 후보 정렬용이며 정답 확률이 아님."""
    if not a or not b:
        return 0.0
    return round(SequenceMatcher(None, a, b).ratio(), 3)


def match_customer(db: Session, workspace_id: int, vendor_name: str | None,
                   biz_no: str | None, required_role: str | None = None) -> dict:
    """거래처 매칭 — 사업자번호·이름이 서로 다른 거래처를 가리키면 자동 확정하지 않는다.

    required_role: 'supplier'(매입) 또는 'customer'(매출).
    status: matched / review / not_found / blocked
    """
    extracted_name = (vendor_name or "").strip() or None
    bizno_digits = _norm_bizno(biz_no)
    result = {
        "status": "not_found", "method": "no_match", "matched": None, "candidates": [],
        "extracted": {"vendor_name": vendor_name, "business_number": biz_no},
        "review_required": False, "reasons": [],
    }
    if not extracted_name and not bizno_digits:
        result["reasons"].append("거래처명과 사업자등록번호가 모두 추출되지 않았습니다")
        result["review_required"] = True
        return result

    customers = list(db.scalars(select(Customer).where(Customer.workspace_id == workspace_id)).all())
    if not customers:
        result["reasons"].append("등록된 거래처가 없습니다 — 신규 거래처 등록이 필요합니다")
        result["review_required"] = True
        return result

    by_bizno: dict[str, list] = {}
    by_name: dict[str, list] = {}
    for c in customers:
        c_digits = _norm_bizno(c.biz_no)
        if c_digits:
            by_bizno.setdefault(c_digits, []).append(c)
        by_name.setdefault(c.name.strip(), []).append(c)

    def role_check(c: Customer) -> str | None:
        if not c.is_active:
            return "비활성 거래처는 신규 거래에 사용할 수 없습니다"
        if required_role and c.relation is not None:
            if required_role == "supplier" and c.relation not in ("supplier", "both"):
                return "매입 거래는 공급업체 또는 겸용 거래처만 가능합니다"
            if required_role == "customer" and c.relation not in ("customer", "both"):
                return "매출 거래는 고객사 또는 겸용 거래처만 가능합니다"
        return None

    def to_info(c: Customer, score: float | None = None) -> dict:
        info = {
            "id": c.id, "name": c.name, "relation": c.relation, "is_active": c.is_active,
            "biz_no": c.biz_no, "role_blocked_reason": role_check(c),
        }
        if score is not None:
            info["similarity"] = score  # 휴리스틱 점수 — 정답 확률 아님
        return info

    norm = _norm_name(extracted_name)
    biz_hit = by_bizno.get(bizno_digits, []) if bizno_digits else []
    name_hit = by_name.get(extracted_name, []) if extracted_name else []

    # 1순위: 사업자등록번호 정확 일치
    if biz_hit:
        c = biz_hit[0]
        result["method"] = "bizno_exact"
        result["matched"] = to_info(c)
        result["candidates"] = [to_info(x) for x in biz_hit]
        conflict = bool(extracted_name) and _norm_name(c.name) != norm and c.name.strip() != extracted_name
        if conflict:
            result["status"] = "review"
            result["review_required"] = True
            result["reasons"].append("사업자등록번호와 거래처명이 서로 다른 거래처를 가리킵니다 — 사용자 확인이 필요합니다")
        elif len(biz_hit) > 1:
            result["status"] = "review"
            result["review_required"] = True
            result["reasons"].append("동일 사업자등록번호의 거래처가 여러 개입니다")
        elif role_check(c):
            result["status"] = "blocked"
            result["review_required"] = True
            result["reasons"].append(role_check(c))
        else:
            result["status"] = "matched"
        return result

    # 2순위: 거래처명 정확 일치
    if name_hit:
        if len(name_hit) > 1:
            result["method"] = "name_exact"
            result["status"] = "review"
            result["review_required"] = True
            result["candidates"] = [to_info(x) for x in name_hit]
            result["reasons"].append("동일 이름의 거래처가 여러 개입니다 — 자동으로 선택하지 않습니다")
            return result
        c = name_hit[0]
        result["method"] = "name_exact"
        result["matched"] = to_info(c)
        if role_check(c):
            result["status"] = "blocked"
            result["review_required"] = True
            result["reasons"].append(role_check(c))
        elif bizno_digits and _norm_bizno(c.biz_no) and _norm_bizno(c.biz_no) != bizno_digits:
            result["status"] = "review"
            result["review_required"] = True
            result["reasons"].append("거래처명은 일치하나 사업자등록번호가 다릅니다 — 사용자 확인이 필요합니다")
        else:
            result["status"] = "matched"
        return result

    # 3순위: 정규화 이름 일치 — OCR 오인식 가능성으로 항상 사용자 확인
    norm_hits = [c for c in customers if norm and _norm_name(c.name) == norm]
    if norm_hits:
        result["method"] = "name_normalized"
        result["matched"] = to_info(norm_hits[0])
        result["status"] = "review"
        result["review_required"] = True
        result["candidates"] = [to_info(x) for x in norm_hits]
        result["reasons"].append("공백 등을 제거하면 일치하나 원문이 다릅니다 — OCR 오인식 가능성이 있어 확인이 필요합니다")
        return result

    # 4순위: 유사 후보 — 정렬만 제공, 자동 확정하지 않음
    scored = []
    for c in customers:
        score = max(_similarity(norm, _norm_name(c.name)),
                    _similarity(extracted_name or "", c.name) * 0.9)
        if score >= 0.5:
            scored.append((score, c))
    scored.sort(key=lambda x: -x[0])
    if scored:
        result["method"] = "name_similar"
        result["candidates"] = [to_info(c, s) for s, c in scored[:5]]
        result["status"] = "review"
        result["review_required"] = True
        result["reasons"].append("정확히 일치하는 거래처가 없습니다 — 유사 후보 중 선택하거나 신규 등록이 필요합니다")
        return result

    # 5순위: 매칭 없음 — 신규 등록 필요(자동 생성 금지)
    result["reasons"].append("일치하는 거래처가 없습니다 — 신규 거래처 등록이 필요합니다(자동 생성되지 않습니다)")
    result["review_required"] = True
    return result


def match_product(db: Session, workspace_id: int, item: dict) -> dict:
    """상품 매칭 — 코드·이름이 충돌하면 사용자 검토. 자동 생성 금지."""
    name = (item.get("name") or "").strip() or None
    code = (item.get("code") or item.get("sku") or "").strip() or None
    result = {
        "status": "not_found", "method": "no_match", "matched": None, "candidates": [],
        "extracted": {"name": item.get("name"), "code": item.get("code")},
        "review_required": False, "reasons": [],
    }
    if not name and not code:
        result["review_required"] = True
        result["reasons"].append("상품명·상품코드가 모두 없습니다")
        return result

    products = list(db.scalars(select(Product).where(Product.workspace_id == workspace_id)).all())

    def info(p: Product, score: float | None = None) -> dict:
        out = {
            "id": p.id, "sku": p.sku, "name": p.name, "category": p.category, "unit": p.unit,
            "is_active": p.is_active, "track_inventory": p.track_inventory,
        }
        if score is not None:
            out["similarity"] = score
        return out

    def finish(hit: Product, method: str, extra_review: str | None = None) -> dict:
        result["method"] = method
        result["matched"] = info(hit)
        if not hit.is_active:
            result["status"] = "blocked"
            result["review_required"] = True
            result["reasons"].append("비활성 상품은 신규 거래에 사용할 수 없습니다")
        elif extra_review:
            result["status"] = "review"
            result["review_required"] = True
            result["reasons"].append(extra_review)
        else:
            result["status"] = "matched"
        return result

    by_sku = {p.sku: p for p in products}
    by_name: dict[str, list] = {}
    for p in products:
        by_name.setdefault(p.name.strip(), []).append(p)

    # 1순위: 상품코드 정확 일치
    if code and code in by_sku:
        hit = by_sku[code]
        conflict = None
        if name and _norm_name(hit.name) != _norm_name(name) and hit.name.strip() != name:
            conflict = "추출된 상품코드와 상품명이 서로 다른 상품을 가리킵니다 — 사용자 확인이 필요합니다"
        return finish(hit, "code_exact", conflict)

    # 2순위: 상품명 정확 일치
    if name and name in by_name:
        hits = by_name[name]
        if len(hits) > 1:
            result["method"] = "name_exact"
            result["status"] = "review"
            result["review_required"] = True
            result["candidates"] = [info(p) for p in hits]
            result["reasons"].append("동일 이름의 상품이 여러 개입니다 — 자동으로 선택하지 않습니다")
            return result
        hit = hits[0]
        conflict = None
        if code and hit.sku != code:
            conflict = "상품명은 일치하나 상품코드가 다릅니다 — 사용자 확인이 필요합니다"
        return finish(hit, "name_exact", conflict)

    # 3순위: 정규화 이름 일치
    norm = _norm_name(name)
    norm_hits = [p for p in products if norm and _norm_name(p.name) == norm]
    if norm_hits:
        out = finish(norm_hits[0], "name_normalized", "공백 등을 제거하면 일치하나 원문이 다릅니다 — 확인이 필요합니다")
        out["candidates"] = [info(p) for p in norm_hits]
        return out

    # 4순위: 유사 후보 — 자동 확정 금지
    scored = []
    for p in products:
        score = _similarity(norm, _norm_name(p.name)) if norm else 0.0
        if score >= 0.5:
            scored.append((score, p))
    scored.sort(key=lambda x: -x[0])
    if scored:
        result["method"] = "name_similar"
        result["candidates"] = [info(p, s) for s, p in scored[:5]]
        result["status"] = "review"
        result["review_required"] = True
        result["reasons"].append("정확히 일치하는 상품이 없습니다 — 유사 후보 중 선택하거나 신규 등록이 필요합니다")
        return result

    result["review_required"] = True
    result["reasons"].append("일치하는 상품이 없습니다 — 신규 상품 등록이 필요합니다(자동 생성되지 않습니다)")
    return result
