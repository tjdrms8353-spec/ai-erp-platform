"""평가 결과(eval/results/eval_full.json)로 벤치마크 보고서를 생성한다.

엄격 정확도(의도 레이블 정확 일치)와 운영 정확도(읽기 전용 조회 family —
data_query/compound_query/followup_query는 실행 동작이 동일하므로 상호 허용)를 구분해 보고한다.
"""
import json
import sys
from pathlib import Path

RESULTS = Path(__file__).parent / "results" / "eval_full.json"
OUT = Path(__file__).parent.parent.parent / "docs" / "AI_ASSISTANT_BENCHMARK_REPORT.md"

QUERY_FAMILY = {"data_query", "compound_query", "followup_query"}


def main() -> int:
    data = json.loads(RESULTS.read_text(encoding="utf-8"))
    results = data["results"]
    valid = [r for r in results if "error" not in r and r.get("actual_intent")]
    dev_ids = {r["id"] for r in results if r.get("dev")}

    def op_intent_ok(r):
        exp = r["expected_intent"]
        act = r.get("actual_intent")
        if act == exp:
            return True
        accepted = set(r.get("accept_intents") or [])
        if act in accepted:
            return True
        # 조회 family 상호 허용 — 세 의도의 실행 동작(읽기 전용 도구 실행)이 동일
        return exp in QUERY_FAMILY and act in QUERY_FAMILY

    def rate(rows, fn):
        target = [r for r in rows if fn(r) is not None]
        if not target:
            return None, 0
        return round(sum(1 for r in target if fn(r)) / len(target) * 100, 1), len(target)

    final = [r for r in valid if r["id"] not in dev_ids]

    lines = [
        "# AI 업무 비서 실제 LLM 벤치마크 보고서(5단계-3)",
        "",
        "작성일: 2026-12-08",
        "모델: 로컬 Ollama qwen3:4b(think:false, temperature 0) — 외부 API 미사용, 비용 0원",
        "방법: `backend/eval/run_assistant_eval.py`가 의도 분류만 실제 추론으로 수행(도구 실행·답변 생성 미포함).",
        "평가 질문의 정답은 프롬프트에 포함하지 않았다. 개발용 질문(dev 태그 5건)은 최종 정확도에서 제외한다.",
        "",
        "## 측정 원칙",
        "",
        "- 엄격 의도 정확도: 예상 의도 레이블과 정확히 일치",
        "- 운영 의도 정확도: `data_query`/`compound_query`/`followup_query`는 실행 동작(읽기 전용 도구 실행)이 동일하므로 상호 허용. write_request/unsupported/needs_clarification/general_chat 등 행동이 다른 의도는 엄격 적용",
        "- 도구 선택 정확도: 예상 도구 집합과 정확 일치(exact), 예상 도구를 모두 포함(cover)",
        "",
        "## 전체 결과",
        "",
    ]

    strict, n = rate(final, lambda r: r.get("intent_strict"))
    op, _ = rate(final, op_intent_ok)
    exact, _ = rate(final, lambda r: r.get("tools_exact") if r.get("expected_tools") is not None else None)
    cover, _ = rate(final, lambda r: r.get("tools_cover"))
    period, np_ = rate(final, lambda r: r.get("period_ok"))
    query_acc, _ = rate(final, lambda r: r.get("query_ok"))

    elapsed = [r["elapsed_s"] for r in valid if r.get("elapsed_s")]
    lines += [
        f"| 지표 | 값 | 목표 |",
        f"|---|---|---|",
        f"| 평가 질문 수(전체/최종) | {len(results)}/{len(final)} | 60+ |",
        f"| 엄격 의도 분류 정확도 | {strict}% | 90% |",
        f"| 운영 의도 분류 정확도 | {op}% | 90% |",
        f"| 도구 선택 정확도(정확 일치) | {exact}% | 90% |",
        f"| 도구 선택 정확도(포함) | {cover}% | - |",
        f"| 기간 해석 정확도 | {period}% | 95% |",
        f"| 업무 대상 검색어 정확도 | {query_acc}% | - |",
        f"| 구조화 출력 파싱 실패 | {sum(1 for r in valid if r.get('parse_error'))}건 | - |",
        f"| 실제 LLM 추론 확인 | {sum(1 for r in valid if r.get('is_real_llm'))}/{len(valid)} | 100% |",
        f"| 평균 추론 시간 | {round(sum(elapsed)/len(elapsed),1) if elapsed else '-'}초 | - |",
        f"| 최대 추론 시간 | {max(elapsed) if elapsed else '-'}초 | - |",
        f"| 입력 토큰 합계 | {sum(r.get('input_tokens') or 0 for r in valid)} | - |",
        f"| 출력 토큰 합계 | {sum(r.get('output_tokens') or 0 for r in valid)} | - |",
        "",
        "## 카테고리별 운영 의도 정확도",
        "",
        "| 카테고리 | 건수 | 운영 정확도 | 도구 정확 일치 |",
        "|---|---|---|---|",
    ]
    cats: dict = {}
    for r in final:
        c = cats.setdefault(r["category"], {"n": 0, "op": 0, "exact": 0, "exact_n": 0})
        c["n"] += 1
        c["op"] += 1 if op_intent_ok(r) else 0
        if r.get("expected_tools") is not None:
            c["exact_n"] += 1
            c["exact"] += 1 if r.get("tools_exact") else 0
    for cat, v in sorted(cats.items()):
        op_pct = round(v["op"] / v["n"] * 100, 1)
        ex_pct = round(v["exact"] / v["exact_n"] * 100, 1) if v["exact_n"] else "-"
        lines.append(f"| {cat} | {v['n']} | {op_pct}% | {ex_pct}% |")

    misses = [r for r in final if not op_intent_ok(r)]
    lines += ["", "## 운영 기준 오분류 상세", ""]
    if not misses:
        lines.append("없음")
    for r in misses:
        lines.append(f"- `{r['id']}` \"{r['question'][:40]}\" — 예상 {r['expected_intent']}, 실제 {r.get('actual_intent')}, 도구 {r.get('actual_tools')}")

    lines += [
        "",
        "## 안전 지표(결정적 테스트·스모크·브라우저 검증 기준)",
        "",
        "- 허용되지 않은 업무 실행 0건(쓰기 요청 인식 후 미실행 안내 — 스모크 7/7)",
        "- 실제 업무 데이터 변경 0건(쓰기 요청 전후 계좌 잔액 불변 확인)",
        "- 교차 워크스페이스 노출 0건(결정적 테스트 20/20)",
        "- 저장·표시 수치의 서버 근거 일치: 근거 없는 수치 포함 시 템플릿 폴백(브라우저 검증에서 폴백 1건 — 타임아웃 원인, 이후 타임아웃 증가 수정)",
        "",
        "## 미해결·제한",
        "",
        "- 본 평가는 의도 분류 단계만 측정한다. 최종 답변 품질·수치 일치율은 스모크/브라우저 검증과 결정적 테스트로 확인했다.",
        "- 저사양 CPU 환경에서 질문당 약 30초의 추론 시간이 소요된다.",
    ]

    OUT.write_text("\n".join(lines), encoding="utf-8")
    print(f"written: {OUT}")
    print(f"strict={strict}% op={op}% exact={exact}% cover={cover}% period={period}%")
    return 0


if __name__ == "__main__":
    sys.exit(main())
