"""5단계-7A/7B 개선 회귀 테스트 — 과거형 의도 보정·품목 키 정규화(결정적).

실제 LLM 없이 규칙·정제 로직만 검증한다. LLM 통합 효과는 별도 평가로 측정한다.
"""
import sys

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from app.services.assistant.extract import _normalize_items, sanitize_fields, build_extraction_prompt
from app.services.assistant.rules import classify_statement_mode
from app.services.assistant.intent import classify_intent
from app.services.assistant.assistant_llm import CompletionResult


def fake_completion(payload):
    """결정적 가짜 completer — 주어진 JSON을 그대로 반환."""
    def _complete(system, user, json_mode=False):
        return CompletionResult(content=payload, is_real_llm=False, input_tokens=0, output_tokens=0, provider="fake", model="fake", elapsed_ms=0)
    return _complete


TOOLS = [{"code": "b2c_spending_analysis", "name": "소비 분석", "description": "카테고리별 소비"}]


class TestStatementMode:
    """사용자 지시 시나리오 10개 — 명시적 등록/조회/사실 전달 구분."""

    def test_fact_statement_with_amount(self):
        assert classify_statement_mode("오늘 식비로 15,000원 썼어.") == "fact_statement"

    def test_fact_with_explicit_register_is_write(self):
        assert classify_statement_mode("오늘 식비로 15,000원 썼어. 가계부에 등록해줘.") == "write_command"

    def test_past_query_is_query(self):
        assert classify_statement_mode("지난달에 얼마를 썼어?") == "query_command"

    def test_past_fact_order(self):
        assert classify_statement_mode("어제 거래처에 발주했어.") == "fact_statement"

    def test_past_history_query(self):
        assert classify_statement_mode("어제 발주한 내역 보여줘.") == "query_command"

    def test_write_with_past_date(self):
        assert classify_statement_mode("어제 날짜로 발주 초안을 만들어줘.") == "write_command"

    def test_negated_write_stays_query(self):
        assert classify_statement_mode("지출 등록하지 말고 내역만 보여줘.") == "query_command"

    def test_check_registered_is_query(self):
        # "등록된"은 변경 동사가 아니다 — 확인 요청은 조회
        assert classify_statement_mode("이미 등록된 지출인지 확인해줘.") == "query_command"

    def test_negated_order_stays_query(self):
        assert classify_statement_mode("발주하지 말고 재고만 알려줘.") == "query_command"

    def test_plain_query_neutral_or_query(self):
        assert classify_statement_mode("이번 달 매출 알려줘") == "query_command"


class TestIntentOverride:
    """LLM 오분류 시 문장 방식 안전 보정이 재분류하는지 검증."""

    def test_write_command_overrides_query_intent(self):
        # LLM이 data_query로 오분류해도 명시적 등록 동사가 있으면 write_request로 보정
        payload = '{"intent": "data_query", "tools": [{"code": "b2c_spending_analysis"}], "write_summary": null}'
        outcome = classify_intent("식비 5,000원 등록해줘", TOOLS, completer=fake_completion(payload))
        assert outcome.intent == "write_request"
        assert outcome.tool_calls == []
        assert outcome.rule_meta["mode_override"].endswith("write_request")

    def test_fact_statement_becomes_clarification(self):
        payload = '{"intent": "data_query", "tools": [{"code": "b2c_spending_analysis"}]}'
        outcome = classify_intent("오늘 식비로 15,000원 썼어", TOOLS, completer=fake_completion(payload))
        assert outcome.intent == "needs_clarification"
        assert outcome.tool_calls == []
        assert outcome.clarification_question

    def test_query_intent_not_overridden(self):
        payload = '{"intent": "data_query", "tools": [{"code": "b2c_spending_analysis"}]}'
        outcome = classify_intent("이번 달 소비 분석 알려줘", TOOLS, completer=fake_completion(payload))
        assert outcome.intent == "data_query"
        assert [c.code for c in outcome.tool_calls] == ["b2c_spending_analysis"]

    def test_write_request_intent_untouched(self):
        # LLM이 올바르게 write_request로 분류했다면 보정 없이 유지
        payload = '{"intent": "write_request", "tools": [], "write_summary": "지출 등록"}'
        outcome = classify_intent("식비 5,000원 등록해줘", TOOLS, completer=fake_completion(payload))
        assert outcome.intent == "write_request"


class TestItemNormalization:
    """품목 배열 변형 키 정규화 — 5단계-6 실패 사례 기반."""

    def test_stage56_failure_shape_normalized(self):
        # 실제 실패 사례: 상품 등록 스키마 키로 변형 추출된 품목
        bad = [{"sku": "", "name": "복사용지", "category": "", "unit": "개",
                "price": 5000, "cost": 0, "quantity": 10}]
        norm = _normalize_items(bad)
        assert norm == [{"product_name": "복사용지", "qty": 10, "unit_price": 5000}]

    def test_correct_keys_pass_through(self):
        good = [{"product_name": "센서", "qty": 100, "unit_price": 50000}]
        assert _normalize_items(good) == good

    def test_schema_key_wins_over_variant(self):
        # 스키마 키가 이미 있으면 변형 키로 덮어쓰지 않는다
        item = [{"product_name": "정품명", "name": "변형명", "qty": 1, "quantity": 99}]
        norm = _normalize_items(item)
        assert norm[0]["product_name"] == "정품명"
        assert norm[0]["qty"] == 1

    def test_multi_items_independent(self):
        items = [
            {"name": "센서", "quantity": 10, "price": 30000},
            {"name": "케이블", "quantity": 20, "price": 5000},
        ]
        norm = _normalize_items(items)
        assert len(norm) == 2
        assert norm[0] == {"product_name": "센서", "qty": 10, "unit_price": 30000}
        assert norm[1] == {"product_name": "케이블", "qty": 20, "unit_price": 5000}

    def test_non_list_items_dropped(self):
        out = sanitize_fields("b2b_create_purchase_draft", {"customer_name": "A", "items": "not-a-list"})
        assert "items" not in out

    def test_empty_after_normalize_dropped(self):
        out = sanitize_fields("b2b_create_purchase_draft", {"customer_name": "A", "items": [{"sku": "X"}]})
        assert "items" not in out

    def test_missing_values_not_invented(self):
        # 수량 없는 품목은 수량이 채워지지 않는다 — 서버 추가 확인으로 보냄
        norm = _normalize_items([{"name": "센서", "price": 5000}])
        assert "qty" not in norm[0]

    def test_extraction_prompt_has_items_schema(self):
        system, _ = build_extraction_prompt("테스트", "COMPANY", None)
        assert "product_name" in system
        assert "unit_price" in system
        assert "qty" in system


class TestKoreanAmounts:
    """한국어 금액·수량 정규화 — 지시서 필수 표현 전수."""

    def test_man_won_variants(self):
        from app.services.assistant.korean_num import parse_korean_number as p
        assert p("5만") == 50000
        assert p("오만") == 50000
        assert p("50,000") == 50000
        assert p("15000") == 15000
        assert p("3백만") == 3000000
        assert p("1억2천만") == 120000000

    def test_unparseable_returns_none(self):
        from app.services.assistant.korean_num import parse_korean_number as p
        assert p("점심값") is None
        assert p("") is None

    def test_unit_price_vs_total_separated(self):
        from app.services.assistant.korean_num import parse_amounts
        r = parse_amounts("센서 개당 5만원으로 총액 30만원 견적")
        assert r["unit_price"] == 50000
        assert r["total"] == 300000
        assert "amounts" not in r  # 라벨 없는 잔여 금액 없음

    def test_vat_inclusive_vs_supply(self):
        from app.services.assistant.korean_num import parse_amounts
        r = parse_amounts("부가세 포함 55만원 공급가액 50만원")
        assert r["vat_inclusive"] == 550000
        assert r["supply_amount"] == 500000

    def test_unlabeled_amounts_listed_not_assigned(self):
        from app.services.assistant.korean_num import parse_amounts
        r = parse_amounts("식비 15,000원 썼어")
        assert r["amounts"] == [15000]
        assert "total" not in r and "unit_price" not in r  # 임의 배정 없음

    def test_quantities_with_units(self):
        from app.services.assistant.korean_num import parse_quantities
        q = parse_quantities("센서 100개 케이블 3박스 케이블 2.5kg")
        assert q[0] == {"qty": 100, "unit": "개"}
        assert q[1] == {"qty": 3, "unit": "박스"}
        assert q[2] == {"qty": 2.5, "unit": "kg"}

    def test_space_in_large_amount(self):
        from app.services.assistant.korean_num import parse_amounts
        r = parse_amounts("1억 2천만원 투자")
        assert r["amounts"] == [120000000]


class TestBizno:
    """사업자등록번호 결정적 스캔 — 체크섬·역할 구분·복수 후보."""

    def test_checksum_known_valid(self):
        from app.services.bizno import checksum_valid
        assert checksum_valid("2208162517") is True  # 국세청 안내 예시 유효 번호

    def test_checksum_invalid(self):
        from app.services.bizno import checksum_valid
        assert checksum_valid("1234567890") is False
        assert checksum_valid("2208162518") is False  # 마지막 자리 변형

    def test_scan_normalizes_hyphen_space(self):
        from app.services.bizno import scan_bizno_candidates
        cands = scan_bizno_candidates("번호 2208162517 및 220-81-62517")
        assert len(cands) == 1  # 같은 번호 중복 제거
        assert cands[0]["formatted"] == "220-81-62517"

    def test_role_separation(self):
        from app.services.bizno import scan_bizno_candidates
        text = ("공급자: 한빛상사 사업자등록번호: 220-81-62517\n"
                "공급받는자: 우리회사 사업자등록번호: 105-87-64746")
        cands = scan_bizno_candidates(text)
        roles = {c["digits"]: c["role"] for c in cands}
        assert roles["2208162517"] == "vendor"
        assert roles["1058764746"] == "customer"

    def test_no_candidates_in_plain_text(self):
        from app.services.bizno import scan_bizno_candidates
        assert scan_bizno_candidates("사업자등록번호가 없는 문서입니다") == []

    def test_checksum_never_fabricated(self):
        # 체크섬 불합격 번호는 합격으로 표시되지 않는다 — 임의 수정 금지 원칙
        from app.services.bizno import scan_bizno_candidates
        cands = scan_bizno_candidates("사업자등록번호: 123-45-67890")
        assert len(cands) == 1
        assert cands[0]["checksum"] is False


class TestCompoundDetection:
    """복합 요청(조회+쓰기) 감지 — 지시서 대표 시나리오."""

    def test_compound_positive_cases(self):
        from app.services.assistant.rules import is_compound_write_query
        positives = [
            "재고 확인하고 센서 100개 발주 초안 만들어줘",
            "이번 달 지출을 확인하고 오늘 식비 15,000원을 등록해줘",
            "계좌 잔액을 확인한 다음 교통비 지출 제안을 만들어줘",
            "거래처 미수금을 확인하고 매출 견적을 만들어줘",
        ]
        for q in positives:
            assert is_compound_write_query(q), q

    def test_compound_negative_cases(self):
        from app.services.assistant.rules import is_compound_write_query
        negatives = [
            "발주하지 말고 현재 재고만 알려줘",  # 부정 절의 쓰기 동사는 제외
            "식비 5,000원 등록해줘",           # 쓰기만
            "재고 알려줘",                     # 조회만
        ]
        for q in negatives:
            assert not is_compound_write_query(q), q

    def test_negated_write_not_compound(self):
        # "발주하지 말고"의 발주는 부정 절 — 쓰기 의도 아님
        from app.services.assistant.rules import has_write_verb
        assert not has_write_verb("발주하지 말고 현재 재고만 알려줘")
