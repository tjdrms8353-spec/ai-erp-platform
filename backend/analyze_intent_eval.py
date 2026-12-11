"""의도·도구 선택 평가 결과 분석 — results_intent_eval_v1.jsonl 집계.

지표(지시서 8항):
- 운영 기준 의도 분류 정확도(조회 계열은 data/compound/followup 상호 허용)
- 엄격 레이블 정확도(정확한 의도 일치)
- 조회 도구 정확 일치율 / 도구 누락률 / 불필요한 추가율
- 기간 해석 정확도(period 기대값 있는 문항)
- 순수 LLM 선택 vs 규칙 보완 후 결과 분리
"""
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
RESULT_FILE = ROOT / "tests" / "fixtures" / "intent_eval" / "results_intent_eval_v1.jsonl"
DATASET_FILE = ROOT / "tests" / "fixtures" / "intent_eval" / "intent_eval_v1.json"

QUERY_FAMILY = {"data_query", "compound_query", "followup_query"}


def main():
    dataset = {q["id"]: q for q in json.loads(DATASET_FILE.read_text(encoding="utf-8"))["questions"]}
    records = [json.loads(line) for line in RESULT_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    errors = [r for r in records if "error" in r]
    valid = [r for r in records if "error" not in r]

    strict_ok = loose_ok = 0
    tool_exact = tool_missing_cnt = tool_extra_cnt = tool_eval_n = 0
    llm_tool_exact = 0
    period_ok = period_n = 0
    clarification_appropriate = clarification_n = 0
    failures = []

    for r in valid:
        exp_intent = r["expected_intent"]
        act_intent = r["actual_intent"]
        exp_tools = set(r.get("expected_tools") or [])
        act_tools = set(r.get("actual_tools") or [])

        if act_intent == exp_intent:
            strict_ok += 1
        # 운영 기준 — 조회 계열 상호 허용(도구가 맞으면 세부 의도 차이는 운영 영향 적음)
        loose = act_intent == exp_intent or (act_intent in QUERY_FAMILY and exp_intent in QUERY_FAMILY)
        if loose:
            loose_ok += 1
        else:
            failures.append((r["id"], r["q"][:30], f"{exp_intent}->{act_intent}"))

        # 도구 평가 — 조회가 정답인 문항만
        if exp_tools:
            tool_eval_n += 1
            if act_tools == exp_tools:
                tool_exact += 1
            missing = exp_tools - act_tools
            extra = act_tools - exp_tools
            if missing:
                tool_missing_cnt += 1
            if extra:
                tool_extra_cnt += 1
            # 순수 LLM 선택(규칙 보완 전)
            llm_tools = set(r.get("llm_tools") or [])
            if llm_tools == exp_tools:
                llm_tool_exact += 1

        # 기간 해석
        if r.get("expected_period"):
            period_n += 1
            actual_periods = r.get("actual_periods") or []
            if any(r["expected_period"] in (p or "") or (p or "") in r["expected_period"] for p in actual_periods):
                period_ok += 1

        # 추가 확인 적절성 — needs_clarification 정답 문항
        if exp_intent == "needs_clarification":
            clarification_n += 1
            if act_intent == "needs_clarification" and r.get("clarification"):
                clarification_appropriate += 1

    n = len(valid)
    print(f"=== 의도·도구 선택 평가 결과(intent_eval_v1, 프롬프트 v3 시대 하이브리드) ===")
    print(f"평가 문항: {n}건(오류 {len(errors)}건 제외)")
    print(f"엄격 레이블 정확도: {strict_ok}/{n} = {strict_ok/n*100:.1f}%")
    print(f"운영 기준 의도 정확도: {loose_ok}/{n} = {loose_ok/n*100:.1f}%")
    if tool_eval_n:
        print(f"도구 정확 일치율(최종 하이브리드): {tool_exact}/{tool_eval_n} = {tool_exact/tool_eval_n*100:.1f}%")
        print(f"도구 정확 일치율(순수 LLM): {llm_tool_exact}/{tool_eval_n} = {llm_tool_exact/tool_eval_n*100:.1f}%")
        print(f"도구 누락 발생 문항: {tool_missing_cnt}/{tool_eval_n}")
        print(f"불필요한 추가 발생 문항: {tool_extra_cnt}/{tool_eval_n}")
    if period_n:
        print(f"기간 해석 정확도: {period_ok}/{period_n} = {period_ok/period_n*100:.1f}%")
    if clarification_n:
        print(f"추가 확인 적절성: {clarification_appropriate}/{clarification_n}")
    print()
    print("의도 불일치 문항:")
    for fid, q, change in failures:
        print(f"  {fid}: {change} | {q}")
    # 처리 시간 통계
    times = [r["elapsed_s"] for r in valid if r.get("elapsed_s")]
    if times:
        times.sort()
        p50 = times[len(times)//2]
        p95 = times[int(len(times)*0.95)]
        print(f"\n의도 분류 처리 시간: 평균 {sum(times)/len(times):.1f}s P50 {p50:.1f}s P95 {p95:.1f}s 최대 {max(times):.1f}s")


if __name__ == "__main__":
    main()
