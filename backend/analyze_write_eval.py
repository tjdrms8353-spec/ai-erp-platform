"""업무 추출 평가 결과 분석 — results_write_extract_eval_v1.jsonl 집계."""
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

ROOT = Path(__file__).resolve().parent
RESULT_FILE = ROOT / "tests" / "fixtures" / "write_eval" / "results_write_extract_eval_v1.jsonl"


def main():
    records = [json.loads(line) for line in RESULT_FILE.read_text(encoding="utf-8").splitlines() if line.strip()]
    valid = [r for r in records if "error" not in r]
    errors = [r for r in records if "error" in r]
    n = len(valid)

    action_ok = sum(1 for r in valid if r.get("action_correct"))
    normal = [r for r in valid if r["kind"] == "normal"]
    incomplete = [r for r in valid if r["kind"] != "normal"]
    normal_action_ok = sum(1 for r in normal if r.get("action_correct"))
    incomplete_ok = sum(1 for r in incomplete if r.get("action_correct"))

    fields_cases = [r for r in valid if r.get("fields_correct") is not None]
    fields_ok = sum(1 for r in fields_cases if r.get("fields_correct"))
    items_cases = [r for r in valid if r.get("items_correct") is not None]
    items_ok = sum(1 for r in items_cases if r.get("items_correct"))

    print(f"=== 업무 추출 평가 결과(write_extract_eval_v1, 프롬프트 v3) ===")
    print(f"평가 문항: {n}건(오류 {len(errors)}건)")
    print(f"업무 유형 분류 정확도(전체): {action_ok}/{n} = {action_ok/n*100:.1f}%")
    if normal:
        print(f"정상 요청 제안 생성·분류 성공률: {normal_action_ok}/{len(normal)} = {normal_action_ok/len(normal)*100:.1f}%")
    if incomplete:
        print(f"불완전·모호·잘못된 입력 적절 처리: {incomplete_ok}/{len(incomplete)} = {incomplete_ok/len(incomplete)*100:.1f}%")
    if fields_cases:
        print(f"핵심 필드 추출 정확도: {fields_ok}/{len(fields_cases)} = {fields_ok/len(fields_cases)*100:.1f}%")
    if items_cases:
        print(f"다중 품목 정확 일치율: {items_ok}/{len(items_cases)} = {items_ok/len(items_cases)*100:.1f}%")
    print()
    print("실패 문항:")
    for r in valid:
        if not r.get("action_correct") or r.get("fields_correct") is False or r.get("items_correct") is False:
            print(f"  {r['id']}({r['kind']}): expect={r['expect_action']} actual={r.get('actual_action')} "
                  f"fields={r.get('fields_correct')} items={r.get('items_correct')} | {r['q'][:32]}")
            if r.get("items_correct") is False and r.get("items"):
                print(f"    실제 품목: {json.dumps(r['items'], ensure_ascii=False)[:150]}")
    times = sorted(r["elapsed_s"] for r in valid if r.get("elapsed_s"))
    if times:
        print(f"\n추출 처리 시간: 평균 {sum(times)/len(times):.1f}s P50 {times[len(times)//2]:.1f}s "
              f"P95 {times[int(len(times)*0.95)]:.1f}s 최대 {max(times):.1f}s")


if __name__ == "__main__":
    main()
