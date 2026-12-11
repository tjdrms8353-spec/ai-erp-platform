"""업무 의미 기반 중복 검사 — 파일 해시와 별개로 문서 내용 수준의 중복을 검토.

중복 유형 구분:
- same_file: 동일 파일(SHA-256) — 파일 단계에서 이미 재사용됨
- same_analysis: 동일 분석 결과 재사용
- same_mapping: 동일 매핑 요청(동일 analysis+target+version)
- confirmed_duplicate: 기존 업무 데이터와 확정적 중복(문서번호+거래처+금액 모두 일치)
- possible_duplicate: 유사 문서(일부만 일치) — 확정하지 않고 사용자 검토

다른 워크스페이스 데이터와는 비교하지 않는다.
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.b2b.expense import Expense
from app.db.models.b2b.purchase import Purchase
from app.db.models.b2b.sale import Sale
from app.db.models.b2c.account import PersonalTransaction
from app.db.models.mapping import MappingJob


def check_duplicates(db: Session, workspace_id: int, target_code: str | None,
                     extracted: dict, customer_id: int | None) -> dict:
    """반환: {level, matches: [{type, id, reason}], review_required, summary}"""
    result = {"level": "none", "matches": [], "review_required": False, "summary": ""}
    if not target_code:
        return result

    doc_no = (extracted.get("doc_number") or "").strip() or None
    total = extracted.get("total_amount")
    doc_date = extracted.get("doc_date")
    parsed_date = None
    if isinstance(doc_date, str) and len(doc_date) == 10:
        try:
            y, m, d = (int(p) for p in doc_date.split("-"))
            parsed_date = date(y, m, d)
        except ValueError:
            parsed_date = None

    def amount_eq(a, b) -> bool:
        if a is None or b is None:
            return False
        try:
            return abs(Decimal(str(a)) - Decimal(str(b))) < Decimal("1")
        except Exception:
            return False

    def add(kind: str, level: str, rec_id: int, reason: str):
        result["matches"].append({"type": kind, "id": rec_id, "level": level, "reason": reason})

    # ── B2B 대상: 기존 매입·매출·경비와 비교 ──
    if target_code == "b2b_purchase_draft":
        rows = list(db.scalars(select(Purchase).where(Purchase.workspace_id == workspace_id)).all())
        for p in rows:
            if doc_no and p.doc_no == doc_no and customer_id and p.customer_id == customer_id \
                    and amount_eq(p.total_amount, total):
                add("purchase", "confirmed_duplicate", p.id,
                    f"기존 매입(문서번호 {doc_no}, 동일 거래처·금액)과 확정적으로 중복됩니다")
            elif doc_no and p.doc_no == doc_no:
                add("purchase", "possible_duplicate", p.id,
                    f"동일 문서번호({doc_no})의 매입이 있습니다 — 거래처·금액이 달라 확정하지 않습니다")
            elif customer_id and p.customer_id == customer_id and parsed_date and p.order_date == parsed_date \
                    and amount_eq(p.total_amount, total):
                add("purchase", "possible_duplicate", p.id,
                    "거래처·일자·금액이 같은 매입이 있습니다 — 동일 거래일 수 있으나 확정하지 않습니다")
    elif target_code == "b2b_sale_quote_draft":
        rows = list(db.scalars(select(Sale).where(Sale.workspace_id == workspace_id)).all())
        for s in rows:
            if doc_no and s.doc_no == doc_no and customer_id and s.customer_id == customer_id \
                    and amount_eq(s.total_amount, total):
                add("sale", "confirmed_duplicate", s.id,
                    f"기존 매출(문서번호 {doc_no}, 동일 거래처·금액)과 확정적으로 중복됩니다")
            elif doc_no and s.doc_no == doc_no:
                add("sale", "possible_duplicate", s.id,
                    f"동일 문서번호({doc_no})의 매출이 있습니다 — 거래처·금액이 달라 확정하지 않습니다")
    elif target_code == "b2b_expense":
        rows = list(db.scalars(select(Expense).where(Expense.workspace_id == workspace_id)).all())
        payee = (extracted.get("vendor_name") or "").strip()
        for e in rows:
            if parsed_date and e.expense_date == parsed_date and amount_eq(e.amount, total) \
                    and payee and (e.payee or "").strip() == payee:
                add("expense", "confirmed_duplicate", e.id,
                    "동일 일자·금액·지출처의 경비가 있습니다 — 동일 영수증일 가능성이 높습니다")
            elif parsed_date and e.expense_date == parsed_date and amount_eq(e.amount, total):
                add("expense", "possible_duplicate", e.id,
                    "동일 일자·금액의 경비가 있습니다 — 우연한 일치일 수 있어 확정하지 않습니다")
        # 영수증의 매입 중복 등록 가능성 경고(설계 지시)
        if doc_no:
            for p in db.scalars(select(Purchase).where(Purchase.workspace_id == workspace_id)).all():
                if customer_id and p.customer_id == customer_id and amount_eq(p.total_amount, total):
                    add("purchase", "possible_duplicate", p.id,
                        "동일 영수증이 경비와 매입으로 중복 등록될 가능성이 있습니다")
                    break
    elif target_code == "b2c_transaction":
        rows = list(db.scalars(select(PersonalTransaction).where(
            PersonalTransaction.workspace_id == workspace_id)).all())
        for t in rows:
            if parsed_date and t.txn_date == parsed_date and amount_eq(t.amount, total):
                memo_hit = extracted.get("vendor_name") and extracted["vendor_name"] in (t.memo or "")
                level = "confirmed_duplicate" if memo_hit else "possible_duplicate"
                add("personal_transaction", level, t.id,
                    "동일 일자·금액의 가계부 거래가 있습니다" + ("(메모도 일치)" if memo_hit else " — 확정하지 않습니다"))

    if any(m["level"] == "confirmed_duplicate" for m in result["matches"]):
        result["level"] = "confirmed_duplicate"
        result["review_required"] = True
        result["summary"] = "기존 업무 데이터와 확정적으로 중복되는 항목이 있습니다"
    elif result["matches"]:
        result["level"] = "possible_duplicate"
        result["review_required"] = True
        result["summary"] = "중복 가능성이 있는 유사 문서가 있습니다 — 사용자 검토가 필요합니다"
    return result


def check_mapping_duplicate(db: Session, workspace_id: int, ai_analysis_id: int,
                            target_code: str | None, doc_type_version: int) -> dict:
    """동일 매핑 요청 검사 — 같은 분석·대상·버전의 이전 매핑이 있으면 재사용 안내."""
    if not target_code:
        return {"duplicate": False}
    key = f"analysis:{ai_analysis_id}|target:{target_code}|ver:{doc_type_version}"
    existing = db.scalar(select(MappingJob).where(
        MappingJob.workspace_id == workspace_id,
        MappingJob.mapping_key == key,
    ).order_by(MappingJob.id.desc()))
    if existing is not None:
        return {"duplicate": True, "existing_id": existing.id, "key": key}
    return {"duplicate": False, "key": key}
