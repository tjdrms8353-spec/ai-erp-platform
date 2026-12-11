"""한국어 금액·수량 표현의 결정적 파싱 — LLM 추출값 검증·보조용.

안전 원칙:
- 이 모듈은 텍스트에 명시된 수치만 해석한다. 없는 값을 생성하거나 추론하지 않는다.
- 단가·총액·공급가액·부가세 포함 금액은 라벨이 명시된 경우만 구분한다.
- 해석할 수 없는 표현은 None을 반환한다 — 임의 계산 금지.
"""
import re
from decimal import Decimal

_KO_DIGITS = {"영": 0, "일": 1, "이": 2, "삼": 3, "사": 4, "오": 5, "육": 6, "칠": 7, "팔": 8, "구": 9}
_SMALL_UNITS = {"십": 10, "백": 100, "천": 1000}
_BIG_UNITS = {"만": 10000, "억": 100000000}

_DIGIT_PART = r"[0-9영일이삼사오육칠팔구십백천만억][0-9,.영일이삼사오육칠팔구십백천만억 ]*?"


def _parse_small_section(text: str) -> int | None:
    """'삼백오십'·'3백' 같은 만/억 아래 단위 절을 정수로 해석."""
    text = text.strip()
    if not text:
        return 0
    # 순수 아라비아 숫자
    if re.fullmatch(r"\d[\d,]*", text):
        return int(text.replace(",", ""))
    total = 0
    current = 0
    i = 0
    used = False
    while i < len(text):
        ch = text[i]
        if ch.isdigit():
            # 아라비아 숫자 연속
            j = i
            while j < len(text) and text[j].isdigit():
                j += 1
            current = int(text[i:j])
            used = True
            i = j
            continue
        if ch in _KO_DIGITS:
            current = _KO_DIGITS[ch]
            used = True
        elif ch in _SMALL_UNITS:
            unit = _SMALL_UNITS[ch]
            total += (current if current else 1) * unit
            current = 0
            used = True
        else:
            return None
        i += 1
    total += current
    return total if used else None


def parse_korean_number(text: str) -> Decimal | None:
    """'5만', '오만', '3백만', '1억 2천만', '50,000' 같은 수치 표현을 Decimal로 해석."""
    text = text.strip().replace(" ", "")
    if not text:
        return None
    if re.fullmatch(r"\d[\d,]*(?:\.\d+)?", text):
        return Decimal(text.replace(",", ""))
    # 억/만 단위로 절을 나누어 큰 단위부터 처리
    total = 0
    rest = text
    for big in ("억", "만"):
        if big in rest:
            head, _, rest = rest.partition(big)
            section = _parse_small_section(head) if head else 1
            if section is None:
                return None
            total += section * _BIG_UNITS[big]
    if rest:
        tail = _parse_small_section(rest)
        if tail is None:
            return None
        total += tail
    return Decimal(total) if total or rest == "" and total == 0 and text else (Decimal(total) if total else None)


# 금액 표현 패턴 — 라벨별 의미 구분
_AMOUNT_RE = re.compile(rf"({_DIGIT_PART})\s*원")
_UNIT_PRICE_RE = re.compile(rf"(?:개당|단가\s*)\s*({_DIGIT_PART})\s*원")
_TOTAL_RE = re.compile(rf"(?:총액|합계|총)\s*({_DIGIT_PART})\s*원")
_SUPPLY_RE = re.compile(rf"공급가액\s*({_DIGIT_PART})\s*원")
_VAT_INCL_RE = re.compile(rf"부가세\s*포함\s*({_DIGIT_PART})\s*원")
_QTY_RE = re.compile(r"(\d+(?:\.\d+)?)\s*(개|박스|kg|g|세트|건|권|장|통)")


def parse_amounts(text: str) -> dict:
    """문장에서 라벨이 있는 금액 표현을 구분해 추출.

    반환 키: unit_price/total/supply_amount/vat_inclusive/amounts(라벨 없는 금액 목록).
    라벨 없는 금액이 여러 개면 구분하지 않고 목록으로만 반환한다(임의 배정 금지).
    """
    result: dict = {"amounts": []}
    if not text:
        return result

    def _val(m) -> Decimal | None:
        return parse_korean_number(m.group(1))

    if m := _VAT_INCL_RE.search(text):
        if (v := _val(m)) is not None:
            result["vat_inclusive"] = v
    if m := _SUPPLY_RE.search(text):
        if (v := _val(m)) is not None:
            result["supply_amount"] = v
    if m := _UNIT_PRICE_RE.search(text):
        if (v := _val(m)) is not None:
            result["unit_price"] = v
    if m := _TOTAL_RE.search(text):
        if (v := _val(m)) is not None:
            result["total"] = v
    # 라벨 없는 금액 — 라벨 있는 표현을 제거한 뒤 수집
    stripped = _VAT_INCL_RE.sub(" ", text)
    stripped = _SUPPLY_RE.sub(" ", stripped)
    stripped = _UNIT_PRICE_RE.sub(" ", stripped)
    stripped = _TOTAL_RE.sub(" ", stripped)
    for m in _AMOUNT_RE.finditer(stripped):
        if (v := _val(m)) is not None:
            result["amounts"].append(v)
    return {k: v for k, v in result.items() if v != []}


def parse_quantities(text: str) -> list[dict]:
    """'100개', '3박스', '2.5kg' 같은 수량+단위 표현 목록."""
    out = []
    for m in _QTY_RE.finditer(text or ""):
        out.append({"qty": Decimal(m.group(1)), "unit": m.group(2)})
    return out


def all_amount_values(text: str) -> list[Decimal]:
    """원문의 모든 'X원' 금액 표현을 라벨 무관하게 수집 — 출처 확인(소싱) 전용.

    parse_amounts는 라벨당 하나만 보존하므로 복수 단가가 있는 문장에서는 일부가 누락된다.
    값이 원문에 존재하는지만 확인할 때는 이 함수를 사용한다.
    """
    values = []
    for m in _AMOUNT_RE.finditer(text or ""):
        v = parse_korean_number(m.group(1))
        if v is not None:
            values.append(v)
    return values
