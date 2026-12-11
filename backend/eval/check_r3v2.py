import json, sys
sys.stdout.reconfigure(encoding='utf-8')
r3 = json.load(open('eval/results/eval_r3v2.json', encoding='utf-8'))['results']
for r in sorted(r3, key=lambda x: x['id']):
    print(f"{r['id']}: intent={r.get('actual_intent')} tools={r.get('actual_tools')} exact={r.get('tools_exact')} expected={r.get('expected_tools')}")
