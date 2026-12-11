import json, sys
sys.stdout.reconfigure(encoding='utf-8')
r3 = json.load(open('eval/results/eval_r3v1.json', encoding='utf-8'))['results']
base = {r['id']: r for r in json.load(open('eval/results/eval_r2_v1.json', encoding='utf-8'))['results']}
for r in sorted(r3, key=lambda x: x['id']):
    b = base[r['id']]
    change = ''
    if b.get('tools_exact') != r.get('tools_exact'):
        change = ' *** FAIL->PASS' if r.get('tools_exact') else ' *** PASS->FAIL'
    print(f"{r['id']}: intent={r.get('actual_intent')} tools={r.get('actual_tools')} exact={r.get('tools_exact')}{change}")
