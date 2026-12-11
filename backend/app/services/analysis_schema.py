"""AI 분석 결과 스키마 검증(sv1) — Provider 출력을 저장 전에 검증·정규화.

외부 LLM이나 규칙 기반 Provider가 반환한 값이라도 곧바로 신뢰하지 않는다.
핵심 필드는 누락 시 null로 채우고, 원문 근거가 없는 값은 저장하지 않는다.
"""
from app.services.bizno import scan_bizno_candidates
import json
import re
from datetime import date
from typing import Any

DOCUMENT_TYPES = (
    "receipt", "purchase_order", "statement", "quote", "tax_invoice",
    "receiving_report", "contract", "general", "unknown",
)

# sv1 공통 구조화 필드. 유형별 세부 매핑은 4단계-4 document_types.field_mapping에서 확장한다.
CORE_FIELDS = (
    "business_number", "doc_date", "doc_number",
    "vendor_name", "customer_name", "currency",
    "supply_amount", "tax_amount", "total_amount", "items",
)
STRING_FIELDS = {"business_number", "doc_number", "vendor_name", "customer_name", "currency"}
AMOUNT_FIELDS = {"supply_amount", "tax_amount", "total_amount"}
DIAGNOSTIC_EVIDENCE_KEYS = {"doc_date_invalid"}
MAX_STRING_LEN = 300
MAX_ITEMS = 200

_RE_BIZNO = re.compile(r"^\d{3}-\d{2}-\d{5}$")
_RE_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def _jsonable(value: Any) -> bool:
    try:
        json.dumps(value, ensure_ascii=False)
        return True
    except (TypeError, ValueError):
        return False


def _compact(text: str) -> str:
    return re.sub(r"\s+", "", text or "")


def _evidence_in_source(raw: str, source_text: str) -> bool:
    """원문 근거 포함 여부 — 정확 일치 우선, OCR 공백 오인식 대비 공백 제거 비교."""
    if not raw or not raw.strip():
        return False
    if raw in source_text:
        return True
    # Tesseract 한국어 OCR은 글자 사이 공백을 넣는 경우가 있어 보조 비교만 허용한다.
    return len(raw.strip()) >= 4 and _compact(raw) in _compact(source_text)


def _valid_date(value: str) -> bool:
    if not _RE_DATE.match(value):
        return False
    try:
        y, m, d = (int(part) for part in value.split("-"))
        date(y, m, d)
        return 1990 <= y <= 2100
    except ValueError:
        return False


def _valid_amount(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value <= 10**15


def _validate_items(value: Any) -> tuple[list | None, str | None]:
    """품목 배열 검증 — 알 수 없는 값은 null로 차단하고 경고한다."""
    if value is None:
        return None, None
    if not isinstance(value, list) or len(value) > MAX_ITEMS:
        return None, "items 형식이 올바르지 않거나 최대 개수를 초과했습니다"
    normalized = []
    for idx, item in enumerate(value, 1):
        if not isinstance(item, dict):
            return None, f"items[{idx}]이 객체가 아닙니다"
        row: dict[str, Any] = {}
        for key in ("name", "unit"):
            val = item.get(key)
            if val is not None and not isinstance(val, str):
                return None, f"items[{idx}].{key} 형식이 올바르지 않습니다"
            row[key] = val[:MAX_STRING_LEN] if isinstance(val, str) else None
        for key in ("quantity", "unit_price", "amount"):
            val = item.get(key)
            if val is not None and (not isinstance(val, (int, float)) or isinstance(val, bool) or val < 0):
                return None, f"items[{idx}].{key} 형식이 올바르지 않습니다"
            row[key] = val
        if not _jsonable(row):
            return None, f"items[{idx}]을 JSON으로 저장할 수 없습니다"
        normalized.append(row)
    return normalized, None


def validate_analysis_result(result, source_text: str) -> dict:
    """Provider 결과 검증 후 저장 가능한 형태로 정규화.

    반환: {fatal, warnings, extracted, evidence, needs_review}
    - fatal이 있으면 결과 저장을 실패 처리해야 한다(스키마 자체 붕괴).
    - 필드 수준 문제는 값을 null로 차단하고 경고+검토 필요로 처리한다.
    """
    fatal: list[str] = []
    warnings: list[str] = []
    extracted: dict[str, Any] = {}
    evidence: dict[str, Any] = {}

    if not isinstance(result.doc_type, str) or result.doc_type not in DOCUMENT_TYPES:
        fatal.append("doc_type이 허용된 문서 유형이 아닙니다")
    if not isinstance(result.doc_type_candidates, list) or not all(isinstance(x, str) for x in result.doc_type_candidates):
        fatal.append("doc_type_candidates 형식이 올바르지 않습니다")
    else:
        invalid_candidates = [x for x in result.doc_type_candidates if x not in DOCUMENT_TYPES]
        if invalid_candidates:
            warnings.append("허용되지 않은 문서 유형 후보를 제외했습니다")
    if not isinstance(result.extracted, dict):
        fatal.append("extracted가 JSON 객체가 아닙니다")
    if not isinstance(result.evidence, dict):
        fatal.append("evidence가 JSON 객체가 아닙니다")
    if not isinstance(result.warnings, list) or not all(isinstance(x, str) for x in result.warnings):
        fatal.append("warnings 형식이 올바르지 않습니다")
    if fatal:
        return {"fatal": fatal, "warnings": warnings, "extracted": {}, "evidence": {}, "needs_review": True}

    raw_extracted = result.extracted
    if not _jsonable(raw_extracted) or not _jsonable(result.evidence):
        return {"fatal": ["결과를 JSON으로 저장할 수 없습니다"], "warnings": warnings,
                "extracted": {}, "evidence": {}, "needs_review": True}

    for key in CORE_FIELDS:
        value = raw_extracted.get(key)
        if value == "":
            value = None
        if key in STRING_FIELDS:
            if value is not None and not isinstance(value, str):
                warnings.append(f"{key} 형식이 올바르지 않아 null로 차단했습니다")
                value = None
            elif isinstance(value, str):
                value = value.strip()[:MAX_STRING_LEN] or None
        elif key == "doc_date":
            if value is not None and (not isinstance(value, str) or not _valid_date(value)):
                warnings.append(f"{key}의 날짜 형식 또는 값이 유효하지 않아 null로 차단했습니다")
                value = None
        elif key in AMOUNT_FIELDS:
            if value is not None and not _valid_amount(value):
                warnings.append(f"{key}의 금액 형식이 올바르지 않아 null로 차단했습니다")
                value = None
        elif key == "items":
            value, item_warning = _validate_items(value)
            if item_warning:
                warnings.append(f"{item_warning} — items를 null로 차단했습니다")
        extracted[key] = value

    for key in raw_extracted:
        if key not in CORE_FIELDS:
            warnings.append(f"스키마에 없는 필드({key})는 저장하지 않았습니다")

    # 사업자번호는 정규화된 형태만 신뢰 — 형식이 다르면 null 처리
    if extracted.get("business_number") and not _RE_BIZNO.match(extracted["business_number"]):
        warnings.append("business_number 형식이 올바르지 않아 null로 차단했습니다")
        extracted["business_number"] = None

    allowed_evidence = set(CORE_FIELDS) | DIAGNOSTIC_EVIDENCE_KEYS
    for key, value in result.evidence.items():
        if key not in allowed_evidence:
            warnings.append(f"스키마에 없는 근거({key})는 저장하지 않았습니다")
            continue
        if not isinstance(value, dict):
            warnings.append(f"{key} 근거 형식이 올바르지 않아 제외했습니다")
            continue
        raw = value.get("raw")
        if raw is not None and not isinstance(raw, str):
            warnings.append(f"{key} 근거 raw 형식이 올바르지 않아 제외했습니다")
            continue
        entry = dict(value)
        if raw is not None:
            entry["raw"] = raw[:1000]
            entry["verified"] = _evidence_in_source(raw, source_text)
        evidence[key] = entry

    # null이 아닌 추출 값은 반드시 검증 가능한 원문 근거가 있어야 한다.
    for key in CORE_FIELDS:
        value = extracted.get(key)
        if value is None:
            continue
        ev = evidence.get(key)
        raw = ev.get("raw") if isinstance(ev, dict) else None
        if not raw:
            extracted[key] = None
            warnings.append(f"{key}의 원문 근거가 없어 결과를 차단했습니다")
            continue
        if not ev.get("verified"):
            extracted[key] = None
            ev["unverified"] = True
            warnings.append(f"{key}의 원문 근거를 OCR 원문에서 확인할 수 없어 결과를 차단했습니다")

    # 진단용 근거도 원문에 없으면 신뢰할 수 없음을 표시한다.
    for key in DIAGNOSTIC_EVIDENCE_KEYS:
        ev = evidence.get(key)
        if isinstance(ev, dict) and ev.get("raw") and not ev.get("verified"):
            ev["unverified"] = True
            warnings.append(f"{key}의 원문 근거를 확인할 수 없습니다")

    # 사업자등록번호 결정적 서버 스캔 보완 — LLM 추출과 별개로 OCR 원문을 직접 스캔한다.
    # 원문에 없는 번호는 생성하지 않고, 복수 후보·체크섬 불일치는 사용자 검토로 보낸다.
    bizno_candidates = scan_bizno_candidates(source_text or "")
    extracted_bizno = extracted.get("business_number")
    if extracted_bizno:
        digits_only = extracted_bizno.replace("-", "")
        match = next((cand for cand in bizno_candidates if cand["digits"] == digits_only), None)
        # 체크섬 결과는 진단 정보로 evidence에만 기록한다 — 원문 근거가 검증된 추출은 원문에 충실한 값이며
        # 체크섬 불일치가 반드시 추출 오류를 뜻하지는 않는다(실제 문서의 비표준 번호 가능).
        ev = evidence.get("business_number")
        if match and isinstance(ev, dict):
            ev["checksum"] = bool(match["checksum"])
            if match.get("role"):
                ev["role"] = match["role"]
    else:
        checksum_valid_cands = [cand for cand in bizno_candidates if cand["checksum"]]
        vendor_valid = [cand for cand in checksum_valid_cands if cand["role"] == "vendor"]
        unroled_valid = [cand for cand in checksum_valid_cands if cand["role"] is None and cand["labeled"]]
        chosen = None
        if len(vendor_valid) == 1:
            # 공급자 역할이 확인된 유효 후보가 하나 — 고객사 쪽 번호와 구분된다
            chosen = vendor_valid[0]
        elif not vendor_valid and len(checksum_valid_cands) == 1 and len(unroled_valid) == 1:
            # 역할 표시가 없어도 유효 후보가 문서에 하나뿐이면 보완 대상
            chosen = unroled_valid[0]
        if chosen:
            extracted["business_number"] = chosen["formatted"]
            # 서버 스캔 출처는 evidence에만 기록한다 — 경고로 검토를 강제하지 않는다.
            # (세금계산서처럼 양쪽 번호가 있는 문서가 정상 문서이므로 명확한 경우 검토 강제는 과도하다)
            evidence["business_number"] = {
                "raw": chosen["raw"], "verified": True, "server_scan": True, "checksum": True,
            }
        elif len(vendor_valid) > 1 or (not vendor_valid and len(checksum_valid_cands) > 1 and unroled_valid):
            # 역할 구분으로도 확정할 수 없는 복수 후보 — 임의 선택하지 않고 사용자 검토로 보낸다
            warnings.append("유효한 사업자등록번호 후보가 여러 개입니다 — 공급자 번호를 사용자가 확인해야 합니다")

    provider_warnings = [w[:500] for w in result.warnings]
    all_warnings = provider_warnings + warnings
    needs_review = bool(result.needs_review) or bool(warnings)
    return {
        "fatal": [],
        "warnings": all_warnings,
        "extracted": extracted,
        "evidence": evidence,
        "needs_review": needs_review,
    }
