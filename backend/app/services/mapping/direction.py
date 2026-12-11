"""매입·매출 방향 판단 — 문서 제목이 아닌 발행/수신 관계 근거로만 판단.

판단 근거 우선순위:
1. 현재 워크스페이스의 기업 식별 정보(settings.biz_no/company_name)와 문서의 공급자/수신처 비교
2. 기존 거래처 관계(relation) — 공급업체가 발행이면 매입, 고객사가 수신이면 매출
3. 확정 불가 시 unknown — 임의로 한쪽에 매핑하지 않음

sv1 스키마는 vendor_name(공급/발행처)·customer_name(수신/구매처)을 구분한다.
"""
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.b2b.customer import Customer
from app.db.models.core import Workspace

from .matchers import _norm_bizno, _norm_name

# 방향 판단이 필요한 문서 유형 — 영수증은 지출(매입 방향)이 자명하므로 대상 아님
DIRECTION_DOC_TYPES = ("purchase_order", "statement", "tax_invoice", "quote")


def detect_direction(db: Session, workspace_id: int, extracted: dict, doc_type: str) -> dict:
    """반환: {direction: purchase|sale|unknown|None, evidence: [...], review_required, reasons}

    direction이 None이면 방향 판단이 필요 없는 문서 유형.
    """
    if doc_type not in DIRECTION_DOC_TYPES:
        return {"direction": None, "evidence": [], "review_required": False, "reasons": []}

    result = {"direction": "unknown", "evidence": [], "review_required": False, "reasons": []}
    ws = db.get(Workspace, workspace_id)
    settings = (ws.settings or {}) if ws else {}
    own_bizno = _norm_bizno(settings.get("biz_no"))
    own_name = _norm_name(settings.get("company_name") or (ws.name if ws else None))

    vendor = extracted.get("vendor_name")  # 공급자/발행처
    customer_name = extracted.get("customer_name")  # 공급받는 자/수신처
    biz_no = extracted.get("business_number")  # 발행처 사업자번호(sv1 기준)
    biz_digits = _norm_bizno(biz_no)

    votes: list[str] = []

    # 근거 1: 자사 식별 정보 비교 — 문서에 자사가 '수신처'면 매입, '발행처'면 매출
    if own_bizno and biz_digits:
        if biz_digits == own_bizno:
            votes.append("sale")
            result["evidence"].append("문서 발행처 사업자번호가 현재 워크스페이스 사업자번호와 일치 — 자사 발행이므로 매출 후보")
        else:
            result["evidence"].append("문서 발행처 사업자번호가 자사와 다름 — 외부 발행 문서")
    if own_name:
        if customer_name and _norm_name(customer_name) == own_name:
            votes.append("purchase")
            result["evidence"].append("수신처가 현재 워크스페이스와 일치 — 자사가 받은 문서이므로 매입 후보")
        if vendor and _norm_name(vendor) == own_name:
            votes.append("sale")
            result["evidence"].append("발행처가 현재 워크스페이스와 일치 — 자사가 발행한 문서이므로 매출 후보")

    # 근거 2: 기존 거래처 관계 — 발행처가 공급업체면 매입, 수신처가 고객사면 매출
    if vendor:
        hit = db.scalar(select(Customer).where(
            Customer.workspace_id == workspace_id,
            Customer.name == vendor.strip(),
        ))
        if hit and hit.relation in ("supplier", "both"):
            votes.append("purchase")
            result["evidence"].append(f"발행처 '{vendor}'이(가) 공급업체로 등록되어 있음 — 매입 후보")
        elif hit and hit.relation == "customer":
            votes.append("sale")
            result["evidence"].append(f"발행처 '{vendor}'이(가) 고객사로만 등록되어 있음 — 역할 확인 필요")

    purchase_votes = votes.count("purchase")
    sale_votes = votes.count("sale")
    if purchase_votes > 0 and sale_votes == 0:
        result["direction"] = "purchase"
    elif sale_votes > 0 and purchase_votes == 0:
        result["direction"] = "sale"
    elif purchase_votes > 0 and sale_votes > 0:
        result["direction"] = "unknown"
        result["review_required"] = True
        result["reasons"].append("매입·매출 판단 근거가 서로 충돌합니다 — 사용자 확인이 필요합니다")
    else:
        result["review_required"] = True
        if not own_bizno and not settings.get("company_name"):
            result["reasons"].append(
                "워크스페이스에 기업 식별 정보(사업자번호·상호)가 없고 거래처 관계로도 판단할 수 없습니다 "
                "— 거래 방향 확인이 필요합니다(임의로 매핑하지 않습니다)")
        else:
            result["reasons"].append("발행처·수신처를 확정할 수 없습니다 — 거래 방향 확인이 필요합니다")
    return result
