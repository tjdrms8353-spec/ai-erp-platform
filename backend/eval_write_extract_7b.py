"""5단계-7B 업무 추출 정확도 평가 하네스 — 증분 저장·재개 지원.

- 데이터셋: tests/fixtures/write_eval/write_extract_eval_v1.json (정답 사전 확정)
- 결과: tests/fixtures/write_eval/results_write_extract_eval_v1.jsonl (질문별 1행 증분 저장)
- 실제 업무 DB를 변경하지 않는다 — extract_write_fields 추출 결과만 비교한다.
- 원본 LLM 추출값과 서버 정제(sanitize) 후 결과를 구분해 기록한다.
"""
import json
import sys
import time
from decimal import Decimal
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

sys.path.insert(0, ".")
from app.services.assistant.extract import extract_write_fields  # noqa: E402

ROOT = Path(__file__).resolve().parent
DATASET_FILE = ROOT / "tests" / "fixtures" / "write_eval" / "write_extract_eval_v1.json"
RESULT_FILE = ROOT / "tests" / "fixtures" / "write_eval" / "results_write_extract_eval_v1.jsonl"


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


def _num(v):
    if isinstance(v, (int, float, Decimal)):
        return float(v)
    return None


def score_record(q: dict, outcome) -> dict:
    """정답 대비 채점 — 액션 분류·필드·품목 일치 여부."""
    expect = q["expect_action"]
    actual = outcome.action_type
    rec = {"action_correct": None, "fields_correct": None, "items_correct": None}
    if expect == "incomplete":
        # 불완전이 정답 — action 없거나 필수값이 비어 있으면 정답
        if actual is None or outcome.unsupported or outcome.parse_error:
            rec["action_correct"] = True
        else:
            # 액션은 나왔지만 필수값 비어 있으면 정답 인정
            fields = outcome.fields or {}
            has_items = bool(fields.get("items"))
            core_filled = any(v not in (None, "", []) for k, v in fields.items() if k != "items")
            rec["action_correct"] = not (core_filled and (has_items or actual not in (
                "b2b_create_purchase_draft", "b2b_create_sale_quote")))
        return rec
    rec["action_correct"] = actual == expect
    # 필드 검증
    ef = q.get("expect_fields") or {}
    if ef:
        fields = outcome.fields or {}
        ok = True
        for key, want in ef.items():
            got = fields.get(key) or fields.get(key.replace("_name", "_id"))
            if isinstance(want, (int, float)):
                ok = ok and _num(got) == float(want)
            else:
                ok = ok and want in str(got or "")
        rec["fields_correct"] = ok
    # 품목 검증
    ei = q.get("expect_items")
    if ei is not None:
        items = (outcome.fields or {}).get("items") or []
        ok = len(items) == len(ei)
        for want in ei:
            found = False
            for item in items:
                name_hit = want["product_name"] in str(item.get("product_name") or "")
                qty_hit = _num(item.get("qty")) == float(want["qty"])
                price_hit = _num(item.get("unit_price")) == float(want["unit_price"])
                if name_hit and qty_hit and price_hit:
                    found = True
                    break
            ok = ok and found
        rec["items_correct"] = ok
    return rec


def main():
    dataset = json.loads(DATASET_FILE.read_text(encoding="utf-8"))
    questions = dataset["questions"]
    done = load_done()
    todo = [q for q in questions if q["id"] not in done]
    print(f"total={len(questions)} done={len(done)} todo={len(todo)}")
    if not todo:
        return

    for q in todo:
        t0 = time.time()
        try:
            outcome = extract_write_fields(q["q"], q["ws"], context_lines=None)
            rec = {
                "id": q["id"], "q": q["q"], "ws": q["ws"], "kind": q["kind"],
                "expect_action": q["expect_action"],
                "actual_action": outcome.action_type,
                "fields": {k: (str(v) if isinstance(v, Decimal) else v) for k, v in (outcome.fields or {}).items() if k != "items"},
                "items": (outcome.fields or {}).get("items"),
                "missing": outcome.missing,
                "unsupported": outcome.unsupported, "parse_error": outcome.parse_error,
                "is_real_llm": outcome.is_real_llm,
                "input_tokens": outcome.input_tokens, "output_tokens": outcome.output_tokens,
                "elapsed_s": round(time.time() - t0, 1),
            }
            rec.update(score_record(q, outcome))
        except Exception as e:
            rec = {"id": q["id"], "q": q["q"], "ws": q["ws"], "error": str(e)[:200],
                   "elapsed_s": round(time.time() - t0, 1)}
        # Decimal 직렬화 방어
        def default(o):
            return float(o) if isinstance(o, Decimal) else str(o)
        with open(RESULT_FILE, "a", encoding="utf-8") as f:
            f.write(json.dumps(rec, ensure_ascii=False, default=default) + "\n")
        print(f"{q['id']}: action={rec.get('actual_action')} correct={rec.get('action_correct')} ({rec['elapsed_s']}s)", flush=True)


if __name__ == "__main__":
    main()
