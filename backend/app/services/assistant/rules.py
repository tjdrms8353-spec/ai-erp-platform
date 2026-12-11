"""결정적 규칙 기반 도구 후보 분석 — LLM 도구 선택 보완용.

설계 원칙:
- 규칙은 LLM을 대체하지 않고 보완한다. 최종 선택은 하이브리드 병합 로직이 결정한다.
- 부정 표현("X 말고", "X하지 말고", "X 빼고")에 포함된 업무 영역은 조회 대상에서 제외한다.
- 인용문·예시("예를 들어", "예:") 안의 업무 용어는 실제 요청이 아닐 수 있어 별도 취급한다.
- 규칙은 읽기 전용 조회 후보만 제시한다 — 쓰기 판단은 의도 분류와 별도 검증에 맡긴다.
- 규칙과 LLM이 충돌하면 임의 확정하지 않는다(파이프라인에서 확인·안전 처리).
"""
import re

# 도구별 업무 용어 사전 — (키워드, 가중치). 길고 구체적인 표현이 높은 가중치.
# B2B
B2B_KEYWORDS: dict[str, list[tuple[str, int]]] = {
    "b2b_sales_overview": [("매출", 2), ("판매", 1), ("견적", 2), ("매출액", 2)],
    "b2b_receivables_overview": [("미수금", 3), ("수금", 3), ("외상", 2), ("받을 돈", 2), ("미수", 2)],
    "b2b_purchase_overview": [("매입", 2), ("발주", 2), ("구매", 1)],
    "b2b_receiving_status": [("미입고", 3), ("입고", 2), ("납품", 1)],
    "b2b_product_inventory_search": [("재고", 2), ("상품", 1), ("품목", 1)],
    "b2b_inventory_movements": [("재고 변동", 3), ("재고 이력", 3), ("입출고", 3), ("재고 수불", 3)],
    "b2b_expense_overview": [("경비", 3), ("비용", 1), ("지출 내역", 1)],
    "b2b_customer_directory": [("거래처", 2), ("고객사", 2), ("공급업체", 2), ("공급처", 2), ("업체", 1), ("고객", 1)],
}
# B2C
B2C_KEYWORDS: dict[str, list[tuple[str, int]]] = {
    "b2c_account_overview": [("잔액", 3), ("계좌", 2), ("자산", 2), ("부채", 2), ("카드값", 2)],
    "b2c_account_transactions": [("계좌별 거래", 3), ("계좌 거래", 2), ("통장 내역", 2)],
    "b2c_finance_summary": [("수입", 2), ("수입과 지출", 3), ("가계부", 2)],
    "b2c_spending_analysis": [("소비", 2), ("카테고리", 2), ("많이 쓴", 3), ("지출 분석", 2), ("소비 분석", 3)],
    "b2c_recent_transactions": [("최근 거래", 3), ("최근 지출", 3), ("최근 수입", 3), ("거래 내역", 2), ("지출 내역", 2)],
    "b2c_schedule_todo_overview": [("일정", 2), ("할 일", 3), ("할일", 3), ("스케줄", 2), ("약속", 1)],
    "b2c_document_search": [("문서", 2), ("계약서", 2), ("파일", 1)],
}
# 공통
COMMON_KEYWORDS: dict[str, list[tuple[str, int]]] = {
    "common_workspace_context": [("워크스페이스", 3), ("내 권한", 3), ("활성 모듈", 2)],
    "common_ai_document_status": [("문서 처리 현황", 3), ("문서 처리 상태", 3), ("ai 문서", 2)],
    "common_review_needed_documents": [("검토 필요", 3), ("검토할 문서", 3), ("검토 대기", 3)],
    "common_registered_documents": [("등록 완료 문서", 3), ("등록된 문서", 2)],
    "common_failed_documents": [("실패 문서", 3), ("반려 문서", 3), ("등록 실패", 3)],
}

ALL_KEYWORDS: dict[str, list[tuple[str, int]]] = {**B2B_KEYWORDS, **B2C_KEYWORDS, **COMMON_KEYWORDS}

# 부정·제외 표현 — 뒤따르는 절은 조회 대상에서 제외
_NEGATION_PATTERNS = [
    re.compile(r"([가-힣\w\s]{1,30}?)\s*(하지 말고|하지말고|말고|빼고|제외하고|없이|말고는)"),
]
# 인용·예시 표현 — 이후 내용은 실제 요청이 아닐 수 있음
_QUOTE_PATTERNS = [
    re.compile(r"[\"'「」『』]([^\"'「」『』]*)[\"'「」『』]"),
]

# 쓰기 의도 감지용 동사 — 조회와 구분되는 명확한 변경 요청 어미
WRITE_VERBS = re.compile(
    r"(등록해|추가해|만들어|생성해|삭제해|지워|수정해|변경해|발주해|넣어|기록해|올려|잡아|남겨)"
)
QUERY_VERBS = re.compile(r"(알려|보여|확인해|확인하|확인한|조회해|찾아|얼마|뭐|무엇|어디|언제|있어|돼|되|나왔)")


def _strip_negated(text: str) -> tuple[str, list[str]]:
    """부정·제외 절을 제거하고 제거된 텍스트를 반환."""
    negated: list[str] = []
    result = text
    for pat in _NEGATION_PATTERNS:
        for m in pat.finditer(text):
            if m.group(1).strip():
                negated.append(m.group(1).strip())
        result = pat.sub(" ", result)
    return result, negated


def _strip_quoted(text: str) -> str:
    result = text
    for pat in _QUOTE_PATTERNS:
        result = pat.sub(" ", result)
    return result


def match_tools(question: str, allowed_codes: set[str]) -> dict[str, int]:
    """질문에서 규칙 기반 도구 후보와 점수를 반환 — 허용된 도구만."""
    body, negated = _strip_negated(question)
    body = _strip_quoted(body)
    neg_text = " ".join(negated)

    scores: dict[str, int] = {}
    hits: dict[str, set[str]] = {}  # 도구별 실제 매칭된 키워드 — 충돌 조정에 사용
    body_norm = body.replace(" ", "")
    neg_norm = neg_text.replace(" ", "")
    for code, keywords in ALL_KEYWORDS.items():
        if code not in allowed_codes:
            continue
        score = 0
        matched: set[str] = set()
        for kw, weight in keywords:
            kw_norm = kw.replace(" ", "")
            if kw_norm in body_norm:
                score += weight
                matched.add(kw_norm)
        if score > 0:
            scores[code] = score
            hits[code] = matched

    # 부정 절의 키워드 점수 차감 — "발주 말고 재고"에서 발주 제외
    for code in list(scores):
        neg_score = sum(w for kw, w in ALL_KEYWORDS[code] if kw.replace(" ", "") in neg_norm)
        if neg_score >= scores[code]:
            del scores[code]
            del hits[code]

    # 입고 문맥 조정: "미입고 발주", "입고되지 않은 발주"의 발주는 매입 조회가 아니라 입고 현황 문맥 —
    # 단 "발주 현황과 입고 현황 비교"처럼 발주가 독립 조회 대상이면 유지한다.
    if "b2b_purchase_overview" in scores and "b2b_receiving_status" in scores:
        purchase_kws = hits["b2b_purchase_overview"]
        receiving_context = (
            "미입고" in body_norm
            or re.search(r"입고[되된지안]\S{0,8}발주", body_norm)
            or re.search(r"입고\s*(되|된|지|안)\s*\S{0,8}발주", body)
        )
        if purchase_kws <= {"발주", "구매"} and receiving_context:
            del scores["b2b_purchase_overview"]
            del hits["b2b_purchase_overview"]

    # 상위-하위 도구 조정: 재고 변동/이력이 명시되면 movements가 검색보다 우선
    if "b2b_inventory_movements" in scores and "b2b_product_inventory_search" in scores:
        if scores["b2b_inventory_movements"] >= 3 and not ({"상품", "품목"} & hits["b2b_product_inventory_search"]):
            del scores["b2b_product_inventory_search"]
            del hits["b2b_product_inventory_search"]

    # 문서 등록 현황 문맥 조정: "등록된/완료된/등록 완료 문서"는 문서 검색이 아니라 등록 현황 조회 —
    # 문서 키워드만으로 b2c_document_search가 매칭된 경우 억제하고 등록 현황 후보를 명시한다.
    if "문서" in body_norm and ("등록" in body_norm or "완료된" in body_norm):
        if "b2c_document_search" in scores and not any(
            kw in body_norm for kw in ("문서 검색", "문서에서", "문서 찾", "계약서 찾", "파일 찾")
        ):
            del scores["b2c_document_search"]
            hits.pop("b2c_document_search", None)
        if "common_registered_documents" in allowed_codes and "common_registered_documents" not in scores:
            scores["common_registered_documents"] = 2
            hits["common_registered_documents"] = {"등록된문서"}

    # 지시어 참조 조정: "이/그/해당/방금/아까 거래처"는 문맥상 이미 특정된 대상 참조이므로
    # 거래처 검색(directory) 후보로 취급하지 않는다.
    if "b2b_customer_directory" in scores:
        if re.search(r"(이|그|해당|방금|아까|앞서|위)\s*(거래처|고객사|공급업체|업체|고객)", body):
            if not re.search(r"(새로운|다른|전체|모든|목록|리스트|찾아|검색)", body):
                del scores["b2b_customer_directory"]
                hits.pop("b2b_customer_directory", None)

    # (제거됨) 고유명사+거래 조회 시 directory 추가 규칙 — r2 평가에서 개선 0·악화 2로
    # 확인되어 제거. 조회 도구는 query 파라미터로 거래처명을 직접 필터링한다.

    # 기간 비교 조정: "지난달이랑 이번 달 소비 비교"처럼 기간 간 비교는 기간별 합계(요약)가 필요 —
    # 소비·지출 분석 후보가 있고 비교 표현과 기간 표현이 함께 있으면 요약 후보를 보완한다.
    if "b2c_spending_analysis" in scores and "b2c_finance_summary" not in scores:
        if "b2c_finance_summary" in allowed_codes:
            if re.search(r"(비교|대비|vs)", body) and re.search(r"(지난달|이번\s*달|저번\s*달|지난해|작년|올해|지난주|이번\s*주)", body):
                scores["b2c_finance_summary"] = 2
                hits["b2c_finance_summary"] = {"기간비교"}

    return scores


# 과거형 지출·거래 서술 동사 — 사실 전달 문장 감지용(조회·등록 동사와 별개)
PAST_FACT_VERBS = re.compile(
    r"(썼어|썼는데|씀|냈어|냈음|결제했|지출했|보냈어|입금했|팔았|발주했|주문했|구매했|받았어|받았음|들어왔|넣었|올렸"
    r"|샀어|샀는데|샀음|도착했|납품했|청구했|완료했|발행했|작성했어)"
)
# 금액 표현 — 아라비아 숫자+원, 한글 금액 단위
AMOUNT_PATTERN = re.compile(r"(\d[\d,]*\s*원|[0-9]+\s*(만\s*원|천\s*원|백만\s*원|억))")


def classify_statement_mode(question: str) -> str:
    """문장의 요청 방식을 결정적으로 분류 — write_command / query_command / fact_statement / neutral.

    의도 분류기(LLM)의 안전 보정 전용. 부정·인용 절을 제거한 본문 기준:
    - 명확한 변경 동사(등록해·만들어 등)가 있으면 write_command — 과거형 서술과 등록 요청이
      함께 있어도 명시적 등록 요청을 우선한다.
    - 조회 동사·의문 표현(알려·보여·확인해·얼마 등)이 있으면 query_command.
    - 둘 다 없고 금액 표현+과거형 지출 서술만 있으면 fact_statement(단순 사실 전달) —
      등록 의도가 명확하지 않으므로 파이프라인에서 확인 질문으로 안내한다.
    """
    body, _ = _strip_negated(question or "")
    body = _strip_quoted(body)
    if not body.strip():
        return "neutral"
    if WRITE_VERBS.search(body):
        return "write_command"
    if QUERY_VERBS.search(body) or "?" in body or "까" in body[-8:]:
        return "query_command"
    if PAST_FACT_VERBS.search(body) and (AMOUNT_PATTERN.search(body) or re.search(r"\d+\s*(개|박스|건)", body)):
        return "fact_statement"
    if PAST_FACT_VERBS.search(body) and re.search(r"(거래처|계좌|카드|매출|매입|발주|지출|경비|입금|견적|주문|납품|세금계산서|청구)", body):
        return "fact_statement"
    return "neutral"


def has_query_signal(question: str) -> bool:
    """조회 의도 신호 존재 여부 — 부정·인용 절 제외 본문 기준."""
    body, _ = _strip_negated(question or "")
    body = _strip_quoted(body)
    return bool(QUERY_VERBS.search(body))


def is_compound_write_query(question: str) -> bool:
    """읽기 전용 조회 + 업무 제안이 결합된 복합 요청 감지.

    명시적 변경 동사와 조회 신호가 모두 있을 때만 True — 어느 한쪽이 없으면
    기존 단일 의도 처리를 유지한다. 조건부 요청("부족하면 발주해줘")은 별도 판단 대상.
    """
    return has_write_verb(question) and has_query_signal(question)


def has_write_verb(question: str) -> bool:
    """명확한 업무 변경 동사 존재 여부 — 부정 절 안이면 제외."""
    body, _ = _strip_negated(question)
    body = _strip_quoted(body)
    return bool(WRITE_VERBS.search(body))


def augment_tool_selection(question: str, llm_codes: list[str], allowed_codes: set[str],
                           max_tools: int = 4) -> tuple[list[str], dict]:
    """LLM 선택과 규칙 후보를 병합 — 누락된 명확한 도구를 보완한다.

    반환: (최종 도구 코드 목록, 병합 메타정보)
    규칙:
    - LLM 선택을 기본 유지한다(LLM이 문맥을 더 잘 이해할 수 있음).
    - 규칙 점수 2 이상의 명확한 후보가 LLM 선택에 없으면 추가한다(복합 조회 누락 보완).
    - 부정 절로 규칙이 제외한 도구를 LLM이 선택한 경우 충돌로 기록한다(임의 삭제는 않음).
    - 최대 개수를 초과하면 규칙 점수가 낮은 추가분부터 제외한다.
    """
    rule_scores = match_tools(question, allowed_codes)
    llm_set = [c for c in llm_codes if c in allowed_codes]
    result = list(llm_set)
    added: list[str] = []
    conflicts: list[str] = []

    # 보수적 규칙 보완 — 점수 2의 일반 업무 명사(거래처·문서 등)는 조회 "객체"로도
    # 자주 출현해 과잉 추가를 유발했다(7A 평가 확인). 점수 3 이상의 구체 용어만 추가하고,
    # 점수 2는 LLM이 도구를 하나도 선택하지 못한 복구 상황에서만 허용한다.
    candidates = sorted(rule_scores.items(), key=lambda x: -x[1])
    for code, score in candidates:
        threshold_ok = score >= 3 or (score >= 2 and not llm_set)
        if threshold_ok and code not in result and len(result) < max_tools:
            result.append(code)
            added.append(code)

    # LLM 선택이 규칙의 부정 판단과 충돌하는지 기록(자동 제거는 하지 않음 — 확인용)
    _, negated = _strip_negated(question)
    if negated:
        neg_text = " ".join(negated).replace(" ", "")
        for code in llm_set:
            for kw, _w in ALL_KEYWORDS.get(code, []):
                if kw.replace(" ", "") in neg_text:
                    conflicts.append(code)
                    break

    meta = {
        "rule_candidates": {k: v for k, v in rule_scores.items()},
        "rule_added": added,
        "rule_conflicts": sorted(set(conflicts)),
        "write_verb_detected": has_write_verb(question),
    }
    return result[:max_tools], meta
