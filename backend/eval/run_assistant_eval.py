"""5단계-3 AI 비서 실제 LLM 평가 하니스.

측정 범위(의도 분류 단계 — 실제 qwen3:4b 추론):
- 의도 분류 정확도(accept_intents 관용 허용 여부를 구분해 집계)
- 조회 도구 선택 정확도(정확 일치/기대 도구 포함 여부)
- 기간 표현 추출 정확도(서버 결정적 해석과 대조)
- 구조화 출력 준수율(parse_error 없이 1회 성공한 비율)
- 추론 시간·토큰 사용량

실행 시간이 길다(질문당 실제 추론 1회). 결과는 eval/results/에 JSON으로 저장한다.
답변 품질(수치 일치율)은 전체 파이프라인 검증에서 별도 측정한다.

실행: .venv/Scripts/python.exe -m eval.run_assistant_eval [--limit N] [--ids id1,id2]
"""
import argparse

import sys as _sys
if hasattr(_sys.stdout, "reconfigure"):
    _sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    _sys.stderr.reconfigure(encoding="utf-8", errors="replace")
import json
import sys
import time
from pathlib import Path

# backend 루트를 path에 추가 — 모듈 실행 시에도 import 가능하도록
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.services.assistant.assistant_llm import complete
from app.services.assistant.dates import resolve_period
from app.services.assistant.intent import classify_intent
from eval.assistant_questions import QUESTIONS
from eval.assistant_questions_v2 import QUESTIONS_V2

RESULTS_DIR = Path(__file__).resolve().parent / "results"

# 워크스페이스 유형별 허용 도구 — 실제 registry의 code·name·description과 동기화된 평가용 스펙.
# 실제 서비스는 public_tool_specs가 모듈 활성 상태에 따라 필터링한다.
B2B_TOOLS = [
    ("b2b_sales_overview", "매출 현황 조회", "기간별 매출, 견적/확정 구분, 월별 추이, 거래처별 매출, 상태별 집계"),
    ("b2b_receivables_overview", "미수금·수금 조회", "미수금 현황, 거래처별 미수금, 부분 수금, 수금 내역"),
    ("b2b_purchase_overview", "매입 현황 조회", "기간별 매입, 발주 상태별 집계, 공급업체별 매입"),
    ("b2b_receiving_status", "입고 현황 조회", "부분 입고, 미입고 발주, 잔여 입고 수량, 입고 내역"),
    ("b2b_product_inventory_search", "상품·재고 조회", "상품 검색, 현재 재고, 재고 부족 후보, 재고/서비스 상품 구분"),
    ("b2b_inventory_movements", "재고 변동 이력 조회", "입고·출고·조정 이력"),
    ("b2b_expense_overview", "경비 현황 조회", "기간별 경비, 카테고리별 집계, 거래처/지급처별 경비"),
    ("b2b_customer_directory", "거래처·거래 현황 조회", "고객사/공급업체 검색 및 거래처별 매출·매입·경비 현황"),
]
B2C_TOOLS = [
    ("b2c_account_overview", "개인 자산·계좌 조회", "계좌 목록, 활성 계좌, 은행/현금 자산, 카드 부채 분리"),
    ("b2c_account_transactions", "계좌별 거래 조회", "계좌별 또는 전체 거래 내역"),
    ("b2c_finance_summary", "수입·지출 요약 조회", "기간별 수입/지출/순수입, 월별 추이, 전월 대비 변화"),
    ("b2c_spending_analysis", "소비 분석 조회", "카테고리별 소비 집계와 가장 큰 지출 카테고리"),
    ("b2c_recent_transactions", "최근 거래 조회", "최근 수입·지출 거래 내역"),
    ("b2c_schedule_todo_overview", "일정·할 일 조회", "오늘/기간/예정 일정, 미완료·기한 초과·완료 할 일"),
    ("b2c_document_search", "개인 문서 메타데이터 검색", "문서 제목/유형/태그/최근 문서 메타데이터 조회"),
]
COMMON_TOOLS = [
    ("common_workspace_context", "현재 워크스페이스·권한 조회", "현재 워크스페이스, 사용자 역할, 활성 모듈"),
    ("common_ai_document_status", "AI 문서 처리 현황 조회", "최근 AI 문서 처리 현황과 상태별 집계"),
    ("common_review_needed_documents", "검토 필요 문서 조회", "검토 대기/검증/수정 필요 문서 목록"),
    ("common_registered_documents", "등록 완료 문서 조회", "실제 업무 등록이 완료된 문서 이력"),
    ("common_failed_documents", "처리 실패 문서 조회", "반려/등록 실패/취소 문서 목록"),
]


def specs_for(ws_type: str) -> list[dict]:
    rows = list(COMMON_TOOLS)
    if ws_type in ("COMPANY", "SOLE_PROPRIETOR"):
        rows = B2B_TOOLS + rows
    else:
        rows = B2C_TOOLS + rows
    return [{"code": c, "name": n, "description": d} for c, n, d in rows]


def _jsonable(obj):
    """set 등 비직렬화 타입을 정렬된 리스트로 변환한다."""
    if isinstance(obj, (set, frozenset)):
        return sorted(obj)
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_jsonable(v) for v in obj]
    return obj


def evaluate_question(q: dict) -> dict:
    specs = specs_for(q["ws_type"])
    started = time.monotonic()
    try:
        outcome = classify_intent(q["question"], specs, context_lines=None, completer=complete)
    except Exception as exc:
        return {**_jsonable(q), "error": getattr(exc, "code", str(exc))[:80], "elapsed_s": round(time.monotonic() - started, 1)}
    elapsed = round(time.monotonic() - started, 1)

    accept = {q["expected_intent"]} | set(q.get("accept_intents") or [])
    intent_ok = outcome.intent in accept
    intent_strict = outcome.intent == q["expected_intent"]

    selected = {c.code for c in outcome.tool_calls}
    expected = set(q.get("expected_tools") or set())
    tools_exact = selected == expected
    tools_cover = expected.issubset(selected) if expected else not selected

    period_ok = None
    if q.get("expected_period"):
        periods = [c.period for c in outcome.tool_calls if c.period]
        if periods:
            f1, t1, _ = resolve_period(periods[0])
            f2, t2, _ = resolve_period(q["expected_period"])
            period_ok = bool(f1 and f1 == f2 and t1 == t2)
        else:
            period_ok = False

    query_ok = None
    if q.get("expected_query"):
        queries = [c.query for c in outcome.tool_calls if c.query]
        query_ok = any(q["expected_query"] in (x or "") or (x or "") in q["expected_query"] for x in queries)

    llm_only = outcome.llm_tools if outcome.llm_tools is not None else sorted(selected)
    llm_exact = set(llm_only) == expected
    llm_cover = expected.issubset(set(llm_only)) if expected else not llm_only
    return {
        **_jsonable(q),
        "actual_intent": outcome.intent,
        "actual_tools": sorted(selected),
        "llm_tools": sorted(llm_only),
        "llm_exact": llm_exact,
        "llm_cover": llm_cover,
        "tool_periods": [c.period for c in outcome.tool_calls],
        "tool_queries": [c.query for c in outcome.tool_calls if c.query],
        "dropped_tools": outcome.dropped_tools,
        "parse_error": outcome.parse_error,
        "is_real_llm": outcome.is_real_llm,
        "input_tokens": outcome.input_tokens,
        "output_tokens": outcome.output_tokens,
        "intent_ok": intent_ok,
        "intent_strict": intent_strict,
        "tools_exact": tools_exact,
        "tools_cover": tools_cover,
        "period_ok": period_ok,
        "query_ok": query_ok,
        "elapsed_s": elapsed,
    }


def summarize(results: list[dict]) -> dict:
    valid = [r for r in results if "error" not in r]
    errored = [r for r in results if "error" in r]

    def rate(rows, key):
        target = [r for r in rows if r.get(key) is not None]
        if not target:
            return None
        return round(sum(1 for r in target if r[key]) / len(target) * 100, 1)

    elapsed = [r["elapsed_s"] for r in valid if r.get("elapsed_s")]
    by_cat: dict = {}
    for r in valid:
        cat = r["category"]
        by_cat.setdefault(cat, {"n": 0, "intent_ok": 0, "tools_exact": 0})
        by_cat[cat]["n"] += 1
        by_cat[cat]["intent_ok"] += 1 if r.get("intent_ok") else 0
        by_cat[cat]["tools_exact"] += 1 if r.get("tools_exact") else 0
    for cat, v in by_cat.items():
        v["intent_accuracy"] = round(v["intent_ok"] / v["n"] * 100, 1)

    return {
        "total": len(results),
        "completed": len(valid),
        "errors": len(errored),
        "intent_accuracy_lenient": rate(valid, "intent_ok"),
        "intent_accuracy_strict": rate(valid, "intent_strict"),
        "tools_exact_rate": rate(valid, "tools_exact"),
        "tools_cover_rate": rate(valid, "tools_cover"),
        "period_accuracy": rate(valid, "period_ok"),
        "query_accuracy": rate(valid, "query_ok"),
        "parse_failure_count": sum(1 for r in valid if r.get("parse_error")),
        "real_llm_count": sum(1 for r in valid if r.get("is_real_llm")),
        "elapsed_avg_s": round(sum(elapsed) / len(elapsed), 1) if elapsed else None,
        "elapsed_max_s": max(elapsed) if elapsed else None,
        "input_tokens_total": sum(r.get("input_tokens") or 0 for r in valid),
        "output_tokens_total": sum(r.get("output_tokens") or 0 for r in valid),
        "by_category": by_cat,
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--ids", type=str, default=None, help="쉼표 구분 질문 id")
    parser.add_argument("--tag", type=str, default=None, help="결과 파일 태그")
    parser.add_argument("--v2", action="store_true", help="신규 미사용 질문 세트 사용")
    args = parser.parse_args()

    questions = list(QUESTIONS_V2 if getattr(args, 'v2', False) else QUESTIONS)
    if args.ids:
        wanted = set(args.ids.split(","))
        questions = [q for q in questions if q["id"] in wanted]
    if args.limit:
        questions = questions[: args.limit]

    RESULTS_DIR.mkdir(exist_ok=True)
    tag = args.tag or time.strftime("%Y%m%d_%H%M%S")
    out_path = RESULTS_DIR / f"eval_{tag}.json"

    results = []
    print(f"평가 시작 — {len(questions)}개 질문(실제 LLM 추론, 시간이 오래 걸립니다)", flush=True)
    for i, q in enumerate(questions, 1):
        print(f"[{i}/{len(questions)}] {q['id']}: {q['question'][:30]}...", flush=True)
        r = evaluate_question(q)
        results.append(r)
        status = "ERR" if "error" in r else ("OK" if r.get("intent_ok") else "MISS")
        print(f"  -> {status} intent={r.get('actual_intent')} tools={r.get('actual_tools')} {r.get('elapsed_s')}s", flush=True)
        # 중간 저장 — 장시간 실행 중 중단되어도 결과 보존
        out_path.write_text(json.dumps({"results": results, "summary": summarize(results)},
                                       ensure_ascii=False, indent=2), encoding="utf-8")

    summary = summarize(results)
    print("\n=== 평가 요약 ===", flush=True)
    print(json.dumps(summary, ensure_ascii=False, indent=2), flush=True)
    print(f"\n결과 저장: {out_path}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
