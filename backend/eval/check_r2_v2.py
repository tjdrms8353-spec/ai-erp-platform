import json, sys
sys.stdout.reconfigure(encoding='utf-8')
data = json.load(open('eval/results/eval_r2_v2.json', encoding='utf-8'))
rs = data['results']
changed = [r for r in rs if r.get('llm_tools') != r.get('actual_tools')]
for r in changed:
    if not r.get('llm_exact') and r.get('tools_exact'):
        kind = 'improved'
    elif r.get('llm_exact') and not r.get('tools_exact'):
        kind = 'broken'
    else:
        kind = 'other'
    print(f"{r['id']} [{kind}] llm={r.get('llm_tools')} final={r.get('actual_tools')} expected={r.get('expected_tools')}")
fails = [r['id'] for r in rs if not r.get('tools_exact')]
print('v2 exact fails:', fails)
