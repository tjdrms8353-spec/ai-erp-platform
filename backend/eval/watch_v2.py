"""v2 완료 대기 후 결과 보존 — 이후 r3 검증을 위해 파일명 확정."""
import json, shutil, time, os, sys
sys.stdout.reconfigure(encoding='utf-8')
src = 'eval/results/eval_r2.json'
dst = 'eval/results/eval_r2_v2.json'
for _ in range(180):
    try:
        if os.path.exists(src):
            data = json.load(open(src, encoding='utf-8'))
            ids = [r['id'] for r in data.get('results', [])]
            if len(ids) >= 33 and ids[0].startswith('v2-'):
                shutil.copy(src, dst)
                # v1과 구분되도록 원본도 v1 이름이 아님을 표시
                print('v2 preserved:', len(ids))
                break
    except Exception:
        pass
    time.sleep(10)
else:
    print('timeout')
