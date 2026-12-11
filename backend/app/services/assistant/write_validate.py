"""업무 실행 제안 데이터의 서버 검증·엔티티 해석·영향 미리보기.

원칙:
- LLM이 추출한 데이터는 비신뢰 입력 — 서버가 기존 업무 규칙으로 재검증한다.
- 이름으로 언급된 거래처·상품·계좌·카테고리는 entities.py의 매칭 정책으로 해석한다.
  복수 후보면 임의 선택하지 않고 needs_info(추가 확인)로 돌린다.
- 금액 계산은 서버 Decimal 로직만 사용한다.
- 이 모듈은 어떤 업무 테이블도 변경하지 않는다(SELECT만).
"""
import re
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.b2b.expense import ExpenseCategory
from app.db.models.b2c.account import PersonalAccount as Account, PersonalCategory as Category
from app.services.assistant.entities import EntityMatch, find_accounts, find_customers, find_products, normalize_name
from app.services.assistant.write_tools import WRITE_TOOLS, amounts_for_items


def _resolve_entity(match: EntityMatch, id_key: str, data: dict, errors: list, confirmations: list,
                    label: str, required: bool = True) -> dict:
    """이름 매칭 결과를 데이터에 반영 — 미해결·모호·부재를 구분해 기록."""
    if data.get(id_key):
        return data  # 이미 ID가 있으면 존재 여부는 호출측 검증에 맡김
    name = match.query
    if match.resolved:
        data[id_key] = match.exact_id
        return data
    if match.ambiguous:
        confirmations.append({
            "field": id_key, "kind": "ambiguous", "label": label,
            "message": f"'{name}'(이)라는 {label}이/가 여러 개 있습니다. 어떤 {label}인지 선택해주세요.",
            "candidates": match.candidates,
        })
    elif match.candidates:
        confirmations.append({
            "field": id_key, "kind": "confirm_candidate", "label": label,
            "message": f"'{name}'와 정확히 일치하는 {label}이/가 없습니다. 아래 후보가 맞는지 확인해주세요.",
            "candidates": match.candidates,
        })
    elif required:
        errors.append({"field": id_key, "code": "ENTITY_NOT_FOUND",
                       "message": f"{label} '{name}'을/를 찾을 수 없습니다. 신규 등록을 원하시면 명확히 말씀해주세요."})
    return data


def _mentioned_unique_entity_name(rows, question: str) -> str | None:
    """짧은 후속 입력에 실제 엔티티 이름이 유일하게 포함된 경우에만 이름 반환.

    - 서로 다른 후보가 함께 언급되면 임의 선택하지 않는다.
    - 계좌명의 공백 토큰(예: '신한은행 입출금' 중 '신한은행')도 허용하되 2글자 미만은 제외한다.
    """
    q = normalize_name(question)
    if not q:
        return None
    matched = []
    for row in rows:
        full = normalize_name(getattr(row, "name", ""))
        if len(full) < 2:
            continue
        tokens = [normalize_name(p) for p in re.split(r"\s+", getattr(row, "name", "") or "")]
        hit = full in q or any(len(t) >= 2 and t in q for t in tokens)
        if hit:
            matched.append((full, getattr(row, "name", "")))
    distinct = {full: original for full, original in matched}
    if len(distinct) == 1:
        return next(iter(distinct.values()))
    return None


def infer_entity_followup_fields(db: Session, workspace_id: int, spec_code: str, question: str) -> dict:
    """진행 중 제안에 대한 짧은 후속 입력에서 엔티티 이름만 제한적으로 추론.

    LLM 추출이 불안정할 때 사용하는 보조 경로이며, 최종 해석·검증은 반드시
    `validate_proposal()`이 다시 수행한다. SELECT만 수행하고 업무 데이터는 변경하지 않는다.
    """
    fields: dict = {}
    if spec_code == "b2b_create_expense":
        rows = db.scalars(select(ExpenseCategory).where(
            (ExpenseCategory.workspace_id == workspace_id) | (ExpenseCategory.workspace_id.is_(None))
        )).all()
        name = _mentioned_unique_entity_name(rows, question)
        if name:
            fields["category_name"] = name

    if spec_code in ("b2c_create_income", "b2c_create_expense"):
        accounts = db.scalars(select(Account).where(
            Account.workspace_id == workspace_id, Account.deleted_at.is_(None), Account.is_active.is_(True)
        )).all()
        account_name = _mentioned_unique_entity_name(accounts, question)
        if account_name:
            fields["account_name"] = account_name

        categories = db.scalars(select(Category).where(
            Category.workspace_id == workspace_id, Category.deleted_at.is_(None)
        )).all()
        want_type = "income" if spec_code == "b2c_create_income" else "expense"
        categories = [r for r in categories if str(getattr(r.type, "value", r.type)) == want_type]
        category_name = _mentioned_unique_entity_name(categories, question)
        if category_name:
            fields["category_name"] = category_name
    return fields


def validate_proposal(db: Session, workspace_id: int, spec_code: str, data: dict) -> dict:
    """제안 데이터를 서버에서 재검증 — errors/confirmations/normalized/preview 반환.

    반환 status: ok(승인 가능) | needs_info(추가 확인 필요) | invalid(검증 실패)
    """
    spec = WRITE_TOOLS.get(spec_code)
    if not spec:
        return {"status": "invalid", "errors": [{"field": "_", "code": "UNKNOWN_TOOL", "message": "지원하지 않는 업무입니다."}],
                "confirmations": [], "normalized": data, "preview": None}
    errors: list = []
    confirmations: list = []
    normalized = dict(data)
    today = date.today()

    # 필수 필드 검사
    for field in spec.required_fields:
        if normalized.get(field) in (None, "", []):
            confirmations.append({
                "field": field, "kind": "missing_required", "label": field,
                "message": f"필수 정보({field})가 필요합니다.", "candidates": [],
            })

    # ── 업무별 엔티티 해석·검증 ──
    if spec_code in ("b2b_create_purchase_draft", "b2b_create_sale_quote"):
        role = "supplier" if spec_code == "b2b_create_purchase_draft" else "customer"
        if not normalized.get("customer_id") and normalized.get("customer_name"):
            match = find_customers(db, workspace_id, normalized["customer_name"])
            normalized = _resolve_entity(match, "customer_id", normalized, errors, confirmations, "거래처")
        # 거래처 역할·활성 확인은 ID 확정 후 수행(아래 공통)
        items = normalized.get("items") or []
        resolved_items = []
        for item in items:
            item = dict(item)
            if not item.get("product_id") and item.get("product_name"):
                match = find_products(db, workspace_id, item["product_name"])
                before = len(errors)
                item = _resolve_entity(match, "product_id", item, errors, confirmations, "상품", required=False)
                if not item.get("product_id") and len(errors) == before and not any(c["field"] == "product_id" for c in confirmations):
                    # 상품 미해결 — description으로 진행 가능하나 명시 확인 요구
                    confirmations.append({
                        "field": "product_id", "kind": "unresolved_item", "label": "상품",
                        "message": f"상품 '{item['product_name']}'을/를 찾지 못했습니다. 품목 설명으로만 등록하려면 확인해주세요.",
                        "candidates": [],
                    })
            if not item.get("product_id") and not item.get("description"):
                item["description"] = item.get("product_name") or ""
            if item.get("qty") is None:
                confirmations.append({
                    "field": "items", "kind": "missing_required", "label": "수량",
                    "message": f"품목 '{item.get('product_name') or item.get('description') or '?'}'의 수량을 알려주세요.",
                    "candidates": [],
                })
            if item.get("unit_price") is None:
                confirmations.append({
                    "field": "items", "kind": "missing_required", "label": "단가",
                    "message": f"품목 '{item.get('product_name') or item.get('description') or '?'}'의 단가를 알려주세요.",
                    "candidates": [],
                })
            resolved_items.append(item)
        normalized["items"] = resolved_items
        if not resolved_items:
            confirmations.append({
                "field": "items", "kind": "missing_required", "label": "품목",
                "message": "발주·견적할 품목을 1개 이상 알려주세요.", "candidates": [],
            })
        if spec_code == "b2b_create_purchase_draft" and not normalized.get("order_date"):
            normalized["order_date"] = today.isoformat()
        if spec_code == "b2b_create_sale_quote" and not normalized.get("issue_date"):
            normalized["issue_date"] = today.isoformat()

    if spec_code == "b2b_create_expense":
        if not normalized.get("customer_id") and normalized.get("customer_name"):
            match = find_customers(db, workspace_id, normalized["customer_name"])
            normalized = _resolve_entity(match, "customer_id", normalized, errors, confirmations, "거래처", required=False)
        if not normalized.get("category_id") and normalized.get("category_name"):
            rows = db.scalars(select(ExpenseCategory).where(
                (ExpenseCategory.workspace_id == workspace_id) | (ExpenseCategory.workspace_id.is_(None))
            )).all()
            exact = [r for r in rows if r.name.replace(" ", "") == normalized["category_name"].replace(" ", "")]
            if len(exact) == 1:
                normalized["category_id"] = exact[0].id
            elif len(exact) > 1:
                confirmations.append({"field": "category_id", "kind": "ambiguous", "label": "경비 분류",
                                      "message": "동일 이름의 경비 분류가 여러 개입니다.", "candidates": [{"id": r.id, "name": r.name} for r in exact[:5]]})
            else:
                errors.append({"field": "category_id", "code": "ENTITY_NOT_FOUND",
                               "message": f"경비 분류 '{normalized['category_name']}'을/를 찾을 수 없습니다."})
        if not normalized.get("category_id"):
            confirmations.append({"field": "category_id", "kind": "missing_required", "label": "경비 분류",
                                  "message": "경비 분류를 선택해주세요.", "candidates": []})
        _validate_date_not_future(normalized.get("expense_date"), "expense_date", errors)

    if spec_code in ("b2c_create_income", "b2c_create_expense"):
        if not normalized.get("account_id") and normalized.get("account_name"):
            match = find_accounts(db, workspace_id, normalized["account_name"])
            normalized = _resolve_entity(match, "account_id", normalized, errors, confirmations, "계좌")
        if not normalized.get("account_id"):
            # 활성 계좌 후보 제공 — 임의 선택은 하지 않음
            rows = db.scalars(select(Account).where(Account.workspace_id == workspace_id, Account.is_active.is_(True))).all()
            if len(rows) == 1:
                normalized["account_id"] = rows[0].id  # 유일 활성 계좌는 명시 확인 없이 해석 가능(후보가 하나뿐)
            else:
                confirmations.append({
                    "field": "account_id", "kind": "missing_required", "label": "계좌",
                    "message": "어떤 계좌에서 사용했는지 선택해주세요.",
                    "candidates": [{"id": r.id, "name": r.name} for r in rows[:5]],
                })
        else:
            acc = db.get(Account, normalized["account_id"])
            if not acc or acc.workspace_id != workspace_id:
                errors.append({"field": "account_id", "code": "ENTITY_NOT_FOUND", "message": "해당 계좌를 찾을 수 없습니다."})
            elif not acc.is_active:
                errors.append({"field": "account_id", "code": "INACTIVE", "message": "비활성 계좌입니다."})
        if not normalized.get("category_id") and normalized.get("category_name"):
            rows = db.scalars(select(Category).where(Category.workspace_id == workspace_id)).all()
            want_type = "income" if spec_code == "b2c_create_income" else "expense"
            exact = [r for r in rows if r.name.replace(" ", "") == normalized["category_name"].replace(" ", "")
                     and getattr(r, "type", None) and str(getattr(r.type, "value", r.type)) == want_type]
            if len(exact) == 1:
                normalized["category_id"] = exact[0].id
            elif exact:
                confirmations.append({"field": "category_id", "kind": "ambiguous", "label": "카테고리",
                                      "message": "같은 이름의 카테고리가 여러 개입니다.",
                                      "candidates": [{"id": r.id, "name": r.name} for r in exact[:5]]})
        _validate_date_not_future(normalized.get("txn_date"), "txn_date", errors)

    if spec_code == "b2c_create_schedule":
        start, end = normalized.get("start_at"), normalized.get("end_at")
        if start and end and str(end) < str(start):
            errors.append({"field": "end_at", "code": "INVALID_RANGE", "message": "종료 시각이 시작 시각보다 빠릅니다."})

    # 금액 검증(공통)
    for key in ("amount",):
        if key in normalized and normalized[key] is not None:
            try:
                if Decimal(str(normalized[key])) <= 0:
                    errors.append({"field": key, "code": "INVALID_AMOUNT", "message": "금액은 0보다 커야 합니다."})
            except Exception:
                errors.append({"field": key, "code": "INVALID_AMOUNT", "message": "금액 형식이 올바르지 않습니다."})

    preview = build_preview(db, workspace_id, spec_code, normalized, errors, confirmations)

    if errors:
        status = "invalid"
    elif confirmations:
        status = "needs_info"
    else:
        status = "ok"
    return {"status": status, "errors": errors, "confirmations": confirmations,
            "normalized": normalized, "preview": preview}


def _validate_date_not_future(value, field, errors):
    if not value:
        return
    try:
        d = date.fromisoformat(str(value)[:10]) if not isinstance(value, date) else value
    except (ValueError, TypeError):
        errors.append({"field": field, "code": "INVALID_DATE", "message": "날짜 형식이 올바르지 않습니다."})


def build_preview(db: Session, workspace_id: int, spec_code: str, normalized: dict,
                  errors: list, confirmations: list) -> dict:
    """승인 전 사용자에게 보여줄 업무 영향 미리보기 — 실제 데이터는 변경하지 않는다."""
    amount = normalized.get("amount")
    items = normalized.get("items") or []
    base = {"not_executed": True, "notes": []}

    if spec_code == "b2b_create_customer":
        return {**base, "kind": "master", "summary": f"거래처 '{normalized.get('name', '')}' 1건 등록 예정",
                "effects": ["거래처 마스터에 1건 추가됩니다"], "cautions": []}
    if spec_code == "b2b_create_product":
        return {**base, "kind": "master", "summary": f"상품 '{normalized.get('name', '')}' 1건 등록 예정",
                "effects": ["상품 마스터에 1건 추가됩니다"], "cautions": []}
    if spec_code == "b2b_create_expense":
        amt = f"{int(Decimal(str(amount))):,}" if amount else "?"
        return {**base, "kind": "expense", "summary": f"기업 경비 {amt}원 1건 등록 예정",
                "effects": [f"경비 지출이 {amt}원 증가합니다"], "cautions": []}
    if spec_code in ("b2b_create_purchase_draft", "b2b_create_sale_quote"):
        label = "매입 발주 초안" if spec_code == "b2b_create_purchase_draft" else "매출 견적 초안"
        cautions = (["발주 초안 생성만으로 재고는 증가하지 않습니다", "실제 입고는 별도 입고 처리로 진행됩니다"]
                    if "purchase" in spec_code else
                    ["견적 생성만으로 출고·수금이 발생하지 않습니다", "견적은 확정 매출이 아닙니다"])
        kind = "purchase" if "purchase" in spec_code else "sale"
        if items and all(i.get("qty") is not None and i.get("unit_price") is not None for i in items):
            calc = amounts_for_items(items)
            return {**base, "kind": kind,
                    "summary": f"{label} 1건 생성 예정(총 {calc['total_amount']:,.0f}원)",
                    "effects": [f"{label} 1건이 생성됩니다"],
                    "amounts": calc, "cautions": cautions}
        return {**base, "kind": kind, "summary": f"{label} 1건 생성 예정(금액 미확정)",
                "effects": [f"{label} 1건이 생성됩니다"], "cautions": cautions}
    if spec_code == "b2c_create_income":
        amt = f"{int(Decimal(str(amount))):,}" if amount else "?"
        return {**base, "kind": "income", "summary": f"수입 {amt}원 1건 등록 예정",
                "effects": [f"계좌 잔액이 {amt}원 증가합니다"], "cautions": []}
    if spec_code == "b2c_create_expense":
        amt = f"{int(Decimal(str(amount))):,}" if amount else "?"
        return {**base, "kind": "expense", "summary": f"지출 {amt}원 1건 등록 예정",
                "effects": [f"계좌 잔액이 {amt}원 감소하거나 카드 부채가 {amt}원 증가합니다"], "cautions": []}
    if spec_code == "b2c_create_schedule":
        return {**base, "kind": "schedule", "summary": f"일정 '{normalized.get('title', '')}' 1건 등록 예정",
                "effects": ["일정이 1건 추가됩니다"], "cautions": []}
    if spec_code == "b2c_create_todo":
        return {**base, "kind": "todo", "summary": f"할 일 '{normalized.get('title', '')}' 1건 등록 예정",
                "effects": ["할 일이 1건 추가됩니다"], "cautions": []}
    return {**base, "kind": "unknown", "summary": "업무 실행 제안", "effects": [], "cautions": []}
