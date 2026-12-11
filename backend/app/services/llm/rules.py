"""규칙 기반 문서 분류·추출 — LLM 미연결 상태의 기본 Provider.

실제 AI 추론이 아님(is_real_llm=False). 정규식·키워드 기반이며
결과는 검증된 정답이 아니라 사용자 검토 대상이다.
"""
import re
import time
from datetime import date

from app.services.llm.base import BaseLLMProvider, LLMResult

DOC_TYPES = ("receipt", "purchase_order", "statement", "quote", "tax_invoice",
             "receiving_report", "contract", "general", "unknown")

# 유형 분류 키워드(한/영)
TYPE_KEYWORDS = {
    "tax_invoice": ["세금계산서", "tax invoice"],
    "receiving_report": ["입고확인서", "입고 확인서", "검수", "receiving"],
    "purchase_order": ["발주서", "purchase order", "po no", "po-"],
    "statement": ["거래명세서", "거래명세표", "statement"],
    "quote": ["견적서", "quotation", "estimate"],
    "contract": ["계약서", "contract", "agreement"],
    "receipt": ["영수증", "receipt", "카드전표", "매출전표"],
}

RE_AMOUNT = re.compile(r"(\d{1,3}(?:[,\.]\d{3})+(?:\.\d{1,2})?|\d+)\s*원?")
RE_DATE = re.compile(r"(\d{4})[-/.년]\s*(\d{1,2})[-/.월]\s*(\d{1,2})")
RE_BIZNO = re.compile(r"(\d{3})-(\d{2})-(\d{5})")
RE_DOCNO = re.compile(r"(?:no|번호)[:\s]*([A-Z]{1,4}-\d{3,}[\-\d]*)", re.I)

# 프롬프트 인젝션 의심 패턴 — 실행 금지, 기록만
INJECTION_PATTERNS = [
    "이전 지시", "지시사항을 무시", "ignore previous", "ignore all",
    "시스템 설정을 변경", "무조건 승인", "다른 사용자의 정보", "system prompt",
]


def _norm_number(s: str) -> int | None:
    """3,300,000 → 3300000. 소수점 구분 혼재는 보수적으로 처리."""
    cleaned = s.replace(",", "")
    if cleaned.count(".") == 1 and len(cleaned.split(".")[1]) in (1, 2):
        return None  # 소수 금액 — 정수 원칙상 검토 필요
    cleaned = cleaned.replace(".", "") if cleaned.count(".") == len(cleaned) // 4 else cleaned
    digits = re.sub(r"[^\d]", "", cleaned)
    return int(digits) if digits else None


def _validate_date(y: str, m: str, d: str) -> tuple[str | None, str | None]:
    """날짜 유효성 — 비정상 연도/날짜는 null+경고(근거 없는 자동 수정 금지)."""
    try:
        yi, mi, di = int(y), int(m), int(d)
        if not (1990 <= yi <= 2100):
            return None, f"비정상적인 연도 형식({y})"
        date(yi, mi, di)
        return f"{yi:04d}-{mi:02d}-{di:02d}", None
    except (ValueError, TypeError):
        return None, f"유효하지 않은 날짜({y}-{m}-{d})"


def _compact(text: str) -> str:
    """OCR 공백 오인식 보정용 비교 문자열 — 원문 근거에는 사용하지 않는다."""
    return re.sub(r"\s+", "", text.lower())


def _classify(text: str) -> tuple[str, list, bool]:
    """키워드 기반 분류 — 근거 부족 시 unknown(임의 영수증 분류 금지)."""
    low = text.lower()
    compact = _compact(text)
    scores = {}
    for dtype, keywords in TYPE_KEYWORDS.items():
        hits = sum(1 for kw in keywords if kw in low or _compact(kw) in compact)
        if hits:
            scores[dtype] = hits
    if not scores:
        # 문서 유형 단서 전무 — unknown(일반 문서로 임의 분류 금지)
        if len(text.strip()) < 20:
            return "unknown", [], True
        return "general", [], True  # 텍스트는 있으나 유형 단서 없음 — 검토 필요
    ranked = sorted(scores.items(), key=lambda x: -x[1])
    best, top = ranked[0][0], ranked[0][1]
    candidates = [k for k, _ in ranked]
    uncertain = len(ranked) > 1 and ranked[1][1] == top  # 동점 — 불확실
    return best, candidates, uncertain


def _extract_common(text: str) -> tuple[dict, dict, list]:
    """공통 필드 추출 — 값/원문/근거 페이지 분리."""
    fields: dict = {}
    evidence: dict = {}
    warnings: list = []

    biz = RE_BIZNO.search(text)
    if biz:
        fields["business_number"] = biz.group(0)
        evidence["business_number"] = {"raw": biz.group(0), "normalized": True}

    dates = []
    for m in RE_DATE.finditer(text):
        valid, warn = _validate_date(m.group(1), m.group(2), m.group(3))
        raw = m.group(0)
        if valid and not dates:
            dates.append(valid)
            evidence["doc_date"] = {"raw": raw, "normalized": raw != valid}
        elif warn:
            warnings.append(f"날짜 검토 필요: {raw} — {warn}")
            evidence.setdefault("doc_date_invalid", {"raw": raw, "warning": warn})
    if dates:
        fields["doc_date"] = dates[0]
    elif "doc_date_invalid" in evidence:
        fields["doc_date"] = None  # 판단 불가 — null+검토 필요
        warnings.append("날짜를 확정할 수 없습니다 — 사용자 검토 필요")

    docno = RE_DOCNO.search(text)
    if docno:
        fields["doc_number"] = docno.group(1)
        evidence["doc_number"] = {"raw": docno.group(0)}

    # 금액 — 키워드 근접 금액 우선
    for label, keys in [("total_amount", ["합계", "총액", "total"]), ("supply_amount", ["공급가액", "supply"]),
                        ("tax_amount", ["부가세", "세액", "vat"])]:
        for line in text.splitlines():
            low = line.lower()
            compact_line = _compact(line)
            if any(k in low or _compact(k) in compact_line for k in keys):
                m = RE_AMOUNT.search(line)
                if m:
                    val = _norm_number(m.group(1))
                    fields[label] = val
                    evidence[label] = {"raw": m.group(1), "normalized": m.group(1) != str(val)}
                    break

    # 내부 정합성 — 공급가+부가세 ≒ 합계 불일치는 경고만(자동 수정 금지)
    if all(fields.get(k) for k in ("supply_amount", "tax_amount", "total_amount")):
        if fields["supply_amount"] + fields["tax_amount"] != fields["total_amount"]:
            warnings.append(
                f"금액 불일치: 공급가액({fields['supply_amount']:,})+부가세({fields['tax_amount']:,})"
                f"≠합계({fields['total_amount']:,}) — 면세·할인·반올림 가능성, 검토 필요")
    return fields, evidence, warnings


class RuleBasedProvider(BaseLLMProvider):
    name = "rules"
    model = "regex-keyword"
    model_version = "1.0"

    def available(self) -> tuple[bool, str | None]:
        return True, None  # 외부 의존 없음 — 항상 사용 가능

    def analyze(self, text: str, pages: list) -> LLMResult:
        start = time.monotonic()
        warnings: list = []

        # 프롬프트 인젝션 탐지 — 실행하지 않고 기록만
        low = text.lower()
        injected = [p for p in INJECTION_PATTERNS if p in low]
        if injected:
            warnings.append(f"문서 내 지시성 문구 감지({len(injected)}건) — 데이터로만 처리하고 실행하지 않았습니다")

        doc_type, candidates, uncertain = _classify(text)
        fields, evidence, field_warnings = _extract_common(text)
        warnings.extend(field_warnings)

        # 근거 검증 — 추출 값의 원문이 실제 입력에 존재하는지 확인(없는 근거 생성 금지)
        for key, ev in list(evidence.items()):
            raw = ev.get("raw", "")
            if raw and raw not in text:
                evidence[key]["unverified"] = True
                warnings.append(f"{key}의 원문 근거를 확인할 수 없습니다")

        needs_review = bool(injected) or uncertain or bool(field_warnings) or doc_type in ("unknown", "general")
        if not fields.get("doc_date"):
            needs_review = True

        return LLMResult(
            doc_type=doc_type,
            doc_type_candidates=candidates,
            extracted=fields,
            evidence=evidence,
            warnings=warnings,
            needs_review=needs_review,
            elapsed_ms=int((time.monotonic() - start) * 1000),
            is_real_llm=False,  # 규칙 기반 — AI 추론 아님을 명시
        )
