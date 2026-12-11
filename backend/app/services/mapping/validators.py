"""금액·수량·날짜 서버 검증 — LLM과 독립된 결정적 계산(qwen3:4b 산수 오류 보완).

원칙:
- LLM 추출 값을 신뢰하지 않고 서버에서 Decimal로 재계산해 비교
- LLM 산수 오류를 원문에 자동 반영하지 않음 — 불일치는 검토 필요로만 표시
- 부가세 10%는 기본 가정일 뿐 모든 문서에 강제하지 않음(면세 등은 검토 필요)
"""
import re
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

MAX_AMOUNT = Decimal("1000000000000")  # 1조 — 비정상 값 차단
MAX_QTY = Decimal("1000000")
TAX_RATE = Decimal("0.1")


def _dec(value: Any) -> Decimal | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        return Decimal(str(value))
    except Exception:
        return None


def _round_won(value: Decimal) -> Decimal:
    """기존 ERP 원화 반올림 정책 — 원 단위 HALF_UP."""
    return value.quantize(Decimal("1"), rounding=ROUND_HALF_UP)


def validate_amounts(extracted: dict) -> dict:
    """금액 검증 — 수량×단가, 품목 합계, 공급가+부가세=총액 비교.

    반환: {valid, errors, warnings, comparison{...}, items[{...}]}
    """
    errors: list[str] = []
    warnings: list[str] = []
    items_out = []
    supply = _dec(extracted.get("supply_amount"))
    tax = _dec(extracted.get("tax_amount"))
    total = _dec(extracted.get("total_amount"))
    items = extracted.get("items") or []

    # 음수·범위 초과 차단
    for label, val in (("공급가액", supply), ("부가세", tax), ("총금액", total)):
        if val is not None and (val < 0 or val > MAX_AMOUNT):
            errors.append(f"{label}이 허용 범위를 벗어났습니다({val})")

    # 품목 검증: 수량×단가 ≒ 금액, 합계 계산
    items_sum = Decimal("0")
    items_valid = True
    for idx, item in enumerate(items, 1):
        if not isinstance(item, dict):
            items_valid = False
            errors.append(f"품목 {idx}의 형식이 올바르지 않습니다")
            continue
        qty = _dec(item.get("quantity"))
        price = _dec(item.get("unit_price"))
        amount = _dec(item.get("amount"))
        row = {"index": idx, "name": item.get("name"), "issues": []}
        for label, val, limit in (("수량", qty, MAX_QTY), ("단가", price, MAX_AMOUNT), ("금액", amount, MAX_AMOUNT)):
            if val is not None and (val < 0 or val > limit):
                row["issues"].append(f"{label}이 허용 범위를 벗어났습니다")
                items_valid = False
        if qty is not None and price is not None and amount is not None:
            calc = _round_won(qty * price)
            row["server_amount"] = int(calc)
            row["extracted_amount"] = int(amount)
            if abs(calc - amount) > 1:  # 원 단위 반올림 오차 1원 허용
                row["issues"].append(f"수량×단가({int(calc)})와 추출 금액({int(amount)})이 다릅니다")
                items_valid = False
        if amount is not None:
            items_sum += amount
        elif qty is not None and price is not None:
            items_sum += _round_won(qty * price)
        items_out.append(row)

    comparison: dict[str, Any] = {}
    # 공급가액 비교 — 품목 합계와 추출 공급가
    if items and supply is not None and items_valid:
        comparison["supply"] = {
            "extracted": int(supply), "server": int(items_sum),
            "diff": int(supply - items_sum),
        }
        if abs(supply - items_sum) > 1:
            warnings.append(f"품목 금액 합계({int(items_sum)})와 추출 공급가액({int(supply)})이 다릅니다")

    # 공급가+부가세=총액 검증 — 문서가 10% 부가세 대상이라고 가정하지 않음
    if supply is not None and tax is not None and total is not None:
        calc_total = supply + tax
        comparison["total"] = {
            "extracted": int(total), "server": int(calc_total),
            "diff": int(total - calc_total),
        }
        if total != calc_total:
            warnings.append(
                f"공급가액+부가세({int(calc_total)})와 총금액({int(total)})이 다릅니다 — "
                "자동 수정하지 않으며 검토가 필요합니다")
    elif total is not None and supply is not None and tax is None:
        # 부가세 미기재 — 10% 대상 여부를 단정할 수 없으므로 참고 정보만 제공
        expected = _round_won(supply * (1 + TAX_RATE))
        comparison["total_no_tax"] = {
            "extracted": int(total), "if_vat10": int(expected),
            "note": "부가세가 추출되지 않았습니다 — 면세·영세·포함가격일 수 있어 단정하지 않습니다",
        }
        if total != supply and total != expected:
            warnings.append("총금액이 공급가액 또는 공급가액+부가세10%와 모두 다릅니다 — 검토가 필요합니다")

    valid = not errors and not any(r["issues"] for r in items_out)
    return {
        "valid": valid, "errors": errors, "warnings": warnings,
        "comparison": comparison, "items": items_out,
    }


_RE_BIZNO = re.compile(r"^\d{3}-?\d{2}-?\d{5}$")
_RE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def validate_date_value(value: Any, label: str = "날짜") -> tuple[bool, str | None]:
    """날짜 검증 — 20226 같은 오인식은 수정하지 않고 오류로만 표시."""
    if value is None:
        return True, None
    if not isinstance(value, str) or not _RE_DATE.match(value):
        return False, f"{label} '{value}'은(는) 유효한 형식(YYYY-MM-DD)이 아닙니다 — 임의로 수정하지 않았습니다"
    try:
        y, m, d = (int(p) for p in value.split("-"))
        date(y, m, d)
        if not (1990 <= y <= 2100):
            return False, f"{label} 연도({y})가 유효 범위를 벗어났습니다"
        return True, None
    except ValueError:
        return False, f"{label} '{value}'은(는) 실제 존재하지 않는 날짜입니다"


def validate_bizno(value: Any) -> tuple[bool, str | None]:
    if value is None:
        return True, None
    if not isinstance(value, str) or not _RE_BIZNO.match(value):
        return False, "사업자등록번호 형식(000-00-00000)이 올바르지 않습니다"
    return True, None


def validate_common_fields(extracted: dict, required: list[str]) -> dict:
    """필수 필드 누락·형식 검증."""
    errors: list[str] = []
    warnings: list[str] = []
    missing = [f for f in required if extracted.get(f) in (None, "", [])]
    for f in missing:
        errors.append(f"필수 필드({f})가 누락되었습니다")

    ok, msg = validate_date_value(extracted.get("doc_date"), "문서 일자")
    if not ok:
        errors.append(msg)
    ok, msg = validate_bizno(extracted.get("business_number"))
    if not ok:
        warnings.append(msg)  # 형식 이상은 경고 — 번호 없는 문서도 있음
    currency = extracted.get("currency")
    if currency and currency != "KRW":
        warnings.append(f"통화({currency})가 KRW가 아닙니다 — 환산 없이 원화로 취급하지 않습니다")
    return {"errors": errors, "warnings": warnings, "missing": missing}
