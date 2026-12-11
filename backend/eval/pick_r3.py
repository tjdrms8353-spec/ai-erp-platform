import json, sys, random
sys.stdout.reconfigure(encoding='utf-8')
out = []
for f, prefix in [('eval/results/eval_r2_v1.json', ''), ('eval/results/eval_r2_v2.json', '')]:
    rs = json.load(open(f, encoding='utf-8'))['results']
    fails = [r['id'] for r in rs if not r.get('tools_exact')]
    passes = [r['id'] for r in rs if r.get('tools_exact')]
    random.seed(42)
    random.shuffle(passes)
    ctrl = passes[:4]
    out += fails + ctrl
    print(f, 'fails:', len(fails), 'controls:', ctrl)
print('R3_IDS=' + ','.join(out))
open('eval/results/r3_ids.txt', 'w').write(','.join(out))
