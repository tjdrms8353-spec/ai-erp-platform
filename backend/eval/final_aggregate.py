"""r2 전체 결과 + r3 재평가 결과를 통합 — 재평가된 질문은 r3 결과로 대체해 최종 추정."""
import json, sys
sys.stdout.reconfigure(encoding='utf-8')

def load(p):
    try:
        return json.load(open(p, encoding='utf-8'))['results']
    except FileNotFoundError:
        return []

def merge(base, overlay):
    by_id = {r['id']: r for r in base}
    for r in overlay:
        by_id[r['id']] = r
    return list(by_id.values())

def pct(rs, key):
    n = len(rs)
    return sum(1 for r in rs if r.get(key)) / n * 100 if n else 0.0

for label, base_f, r3_f in [
    ('v1(64개)', 'eval/results/eval_r2_v1.json', 'eval/results/eval_r3v1.json'),
    ('v2(33개)', 'eval/results/eval_r2_v2.json', 'eval/results/eval_r3v2.json'),
]:
    base = load(base_f)
    r3 = load(r3_f)
    merged = merge(base, r3)
    print(f'== {label} 최종 통합(r3 재평가 {len(r3)}건 반영) ==')
    print(f'  하이브리드 exact: r2 {pct(base, "tools_exact"):.1f}% -> 최종 {pct(merged, "tools_exact"):.1f}%')
    print(f'  순수 LLM exact: r2 {pct(base, "llm_exact"):.1f}% -> 최종 {pct(merged, "llm_exact"):.1f}%')
    print(f'  운영 의도: {pct(merged, "intent_ok"):.1f}% / 엄격: {pct(merged, "intent_strict"):.1f}%')
    # r3에서 바뀐 사례
    base_by = {r['id']: r for r in base}
    for r in r3:
        b = base_by.get(r['id'])
        if b and b.get('tools_exact') != r.get('tools_exact'):
            print(f"  변경 {r['id']}: {'FAIL->PASS' if r.get('tools_exact') else 'PASS->FAIL'}")
    print()
