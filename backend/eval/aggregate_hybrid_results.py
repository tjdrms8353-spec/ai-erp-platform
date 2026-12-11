"""하이브리드 평가 결과 집계 — 순수 LLM/규칙 보완/최종 하이브리드 분리 비교.

사용: python eval/aggregate_hybrid_results.py [--tag r2]
"""
import json
import sys
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

RESULTS = Path(__file__).parent / "results"


def load(tag: str, v2: bool) -> dict:
    name = f"eval_{tag}_{'v2' if v2 else 'v1'}.json" if tag else ("eval_hybrid_v2.json" if v2 else "eval_hybrid_v1.json")
    path = RESULTS / name
    if not path.exists():
        return {}
    return json.load(open(path, encoding="utf-8"))


def metrics(results: list[dict]) -> dict:
    n = len(results)
    if not n:
        return {}
    llm_exact = sum(1 for r in results if r.get("llm_exact"))
    hybrid_exact = sum(1 for r in results if r.get("tools_exact"))
    hybrid_cover = sum(1 for r in results if r.get("tools_cover"))
    intent_lenient = sum(1 for r in results if r.get("intent_ok"))
    intent_strict = sum(1 for r in results if r.get("intent_strict"))
    period = [r for r in results if r.get("period_ok") is not None]
    period_ok = sum(1 for r in period if r.get("period_ok"))
    # 규칙이 도구를 추가한 사례 분석
    rule_changed = [r for r in results if r.get("llm_tools") != r.get("actual_tools")]
    fixed = [r for r in rule_changed if not r.get("llm_exact") and r.get("tools_exact")]
    broken = [r for r in rule_changed if r.get("llm_exact") and not r.get("tools_exact")]
    # 도구 누락·과다 분석(최종 하이브리드 기준)
    missing_total = 0
    extra_total = 0
    for r in results:
        exp = set(r.get("expected_tools") or [])
        act = set(r.get("actual_tools") or [])
        missing_total += len(exp - act)
        extra_total += len(act - exp)
    elapsed = [r.get("elapsed_s", 0) for r in results]
    return {
        "n": n,
        "llm_exact_rate": round(llm_exact / n * 100, 1),
        "hybrid_exact_rate": round(hybrid_exact / n * 100, 1),
        "hybrid_cover_rate": round(hybrid_cover / n * 100, 1),
        "intent_lenient": round(intent_lenient / n * 100, 1),
        "intent_strict": round(intent_strict / n * 100, 1),
        "period_accuracy": round(period_ok / len(period) * 100, 1) if period else None,
        "rule_changed_count": len(rule_changed),
        "rule_fixed": len(fixed),
        "rule_broken": len(broken),
        "tool_missing_total": missing_total,
        "tool_extra_total": extra_total,
        "elapsed_avg": round(sum(elapsed) / n, 1),
        "elapsed_max": round(max(elapsed), 1),
        "llm_calls": n,  # 질문당 의도 분류 1회(재시도 제외)
        "errors": sum(1 for r in results if r.get("error") or r.get("parse_error")),
    }


def failure_list(results: list[dict], limit: int = 30) -> list[str]:
    lines = []
    for r in results:
        if r.get("tools_exact"):
            continue
        exp = r.get("expected_tools") or []
        act = r.get("actual_tools") or []
        llm = r.get("llm_tools") or []
        missing = [t for t in exp if t not in act]
        extra = [t for t in act if t not in exp]
        lines.append(
            f"- {r['id']} [{r.get('category')}] {r['question'][:40]}\n"
            f"  정답={exp} 최종={act} LLM원본={llm} 누락={missing} 추가={extra} 의도={r.get('actual_intent')}(기대 {r.get('expected_intent')})"
        )
        if len(lines) >= limit:
            break
    return lines


def main():
    tag = None
    if "--tag" in sys.argv:
        tag = sys.argv[sys.argv.index("--tag") + 1]
    print(f"=== 하이브리드 평가 집계(tag={tag or 'r1 기본'}) ===\n")
    out = {}
    for label, v2 in [("v1 기존 64개(회귀 평가)", False), ("v2 신규 33개(미사용 일반화 평가)", True)]:
        data = load(tag, v2)
        results = data.get("results", [])
        m = metrics(results)
        out[label] = {"metrics": m, "failures": failure_list(results)}
        print(f"## {label}: {m.get('n', 0)}건")
        if m:
            print(f"  순수 LLM 도구 정확 일치: {m['llm_exact_rate']}%")
            print(f"  최종 하이브리드 도구 정확 일치: {m['hybrid_exact_rate']}%")
            print(f"  도구 커버율(부분 포함): {m['hybrid_cover_rate']}%")
            print(f"  운영 의도 정확도: {m['intent_lenient']}% / 엄격: {m['intent_strict']}%")
            print(f"  기간 해석: {m['period_accuracy']}%")
            print(f"  규칙 변경 {m['rule_changed_count']}건 — 개선 {m['rule_fixed']}·악화 {m['rule_broken']}")
            print(f"  도구 누락 총 {m['tool_missing_total']}·과다 추가 총 {m['tool_extra_total']}")
            print(f"  처리 시간 평균 {m['elapsed_avg']}s·최대 {m['elapsed_max']}s / 파싱 실패 {m['errors']}건")
        print()
    if "--failures" in sys.argv:
        for label, blob in out.items():
            print(f"\n### {label} 도구 불일치 사례")
            print("\n".join(blob["failures"]) or "(없음)")
    # JSON 저장
    dest = RESULTS / f"aggregate_{tag or 'r1'}.json"
    json.dump(out, open(dest, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"\n집계 저장: {dest}")


if __name__ == "__main__":
    main()
