"""v1 결과 완성 시 별도 파일로 보존 — v2 실행이 같은 이름으로 덮어쓰는 것 방지."""
import json, shutil, time, os
src = 'eval/results/eval_r2.json'
dst = 'eval/results/eval_r2_v1_preserved.json'
for _ in range(240):  # 최대 40분 감시
    try:
        if os.path.exists(src):
            data = json.load(open(src, encoding='utf-8'))
            ids = [r['id'] for r in data.get('results', [])]
            # v1은 64개 — v2 시작 시 파일이 초기화되므로 완성 즉시 보존
            if len(ids) >= 64:
                shutil.copy(src, dst)
                print('preserved', len(ids))
                break
    except Exception:
        pass
    time.sleep(10)
