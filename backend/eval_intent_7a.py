"""5단계-7A 의도·도구 선택 정확도 평가 하네스 — 증분 저장·재개 지원.

- 데이터셋: tests/fixtures/intent_eval/intent_eval_v1.json (정답 사전 확정, 평가 전 고정)
- 결과: tests/fixtures/intent_eval/results_intent_eval_v1.jsonl (질문별 1행 증분 저장)
- 순수 LLM 선택(llm_tools)과 규칙 보정 후 최종 결과를 분리 기록한다.
- 중단 후 재실행 시 완료된 질문은 건너뛴다(동일 평가 중복 실행 방지).
- 실제 업무 DB·API를 변경하지 않으며 분류만 수행한다.
"""
import json
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")
from app.services.assistant.intent import classify_intent, QUERY_FAMILY  # noqa: E402
from app.services.assistant.tools import TOOLS  # noqa: E402

ROOT = Path(__file__).resolve().parent
import os
VER = os.environ.get("INTENT_EVAL_VERSION", "v1")
DATASET_FILE = ROOT / "tests" / "fixtures" / "intent_eval" / f"intent_eval_{VER}.json"
RESULT_FILE = ROOT / "tests" / "fixtures" / "intent_eval" / f"results_intent_eval_{VER}.jsonl"

BUSINESS = ("COMPANY", "SOLE_PROPRIETOR")
PERSONAL = ("PERSONAL",)


def specs_for(ws_type: str) -> list[dict]:
    """평가용 도구 스펙 — 모듈 전부 활성 가정, ws 유형으로만 필터."""
    out = []
    for spec in TOOLS.values():
        if ws_type in spec.workspace_types or ws_type == "COMPANY" and "COMPANY" in spec.workspace_types:
            out.append({"code": spec.code, "name": spec.name, "description": spec.description})
    return out


def load_done() -> set:
    done = set()
    if RESULT_FILE.exists():
        for line in RESULT_FILE.read_text(encoding="utf-8").splitlines():
            if line.strip():
                try:
                    done.add(json.loads(line)["id"])
                except json.JSONDecodeError:
                    pass
    return done


def main():
    dataset = json.loads(DATASET_FILE.read_text(encoding="utf-8"))
    questions = dataset["questions"]
    done = load_done()
    todo = [q for q in questions if q["id"] not in done]
    print(f"total={len(questions)} done={len(done)} todo={len(todo)}")
    if not todo:
        return

    specs_cache = {}
    for q in todo:
        ws = q["ws"]
        if ws not in specs_cache:
            specs_cache[ws] = specs_for(ws)
        t0 = time.time()
        try:
            outcome = classify_intent(q["q"], specs_cache[ws], context_lines=None, max_retries=1)
            rec = {
                "id": q["id"], "q": q["q"], "ws": ws,
                "expected_intent": q["intent"], "expected_tools": q.get("tools", []),
                "expected_period": q.get("period"),
                "actual_intent": outcome.intent,
                "actual_tools": [c.code for c in outcome.tool_calls],
                "actual_periods": [c.period for c in outcome.tool_calls if c.period],
                "llm_tools": outcome.llm_tools,
                "rule_meta": outcome.rule_meta,
                "parse_error": outcome.parse_error,
                "is_real_llm": outcome.is_real_llm,
                "input_tokens": outcome.input_tokens, "output_tokens": outcome.output_tokens,
                "elapsed_s": round(time.time() - t0, 1),
                "clarification": outcome.clarification_question,
            }
        except Exception as e:  # 평가 중단 방지 — 실패도 기록
            rec = {"id": q["id"], "q": q["q"], "ws": ws, "error": str(e)[:200],
                   "elapsed_s": round(time.time() - t0, 1)}
        with open(RESULT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False) + "\n")
        status = rec.get("actual_intent", "ERR")
        print(f"{q['id']}: {status} ({rec['elapsed_s']}s)", flush=True)


if __name__ == "__main__":
    main()
