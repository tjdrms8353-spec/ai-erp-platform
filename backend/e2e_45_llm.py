"""4단계-5 실제 LLM 전체 흐름 검증 — 새로운 실제 추론 1건.

실제 파일 → 실제 Tesseract OCR → 실제 Ollama(qwen3:4b) 분석 → 매핑 → 사용자 수정
→ 재검증 → 승인 → 실제 등록 → 잔액·감사 확인.

서버가 LLM_PROVIDER=ollama로 실행 중이어야 한다(기본 .env).
기존 저장 결과 재사용이 아닌 신규 추론 — 문서 1건(저메모리 CPU 기준 약 90~110초 소요).
"""
import sys
import time

import httpx as requests

BASE = "http://127.0.0.1:8000/api/v1"
results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""), flush=True)


pw = "password123"
ts = int(time.time())

e = f"m45llm_{ts}@test.dev"
requests.post(f"{BASE}/auth/register", json={"email": e, "password": pw, "display_name": "t", "workspace_type": "PERSONAL"})
tok = requests.post(f"{BASE}/auth/login", json={"email": e, "password": pw}).json()["access_token"]
me = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
ws = me["workspaces"][0]["id"]
H = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": str(ws)}

acc = requests.post(f"{BASE}/accounts", headers=H,
                    json={"name": "llm은행", "type": "bank", "initial_balance": 1000000}).json()
cats = requests.get(f"{BASE}/categories", headers=H).json()
cat_items = cats["items"] if isinstance(cats, dict) else cats
exp_cat = next((c for c in cat_items if c.get("type") == "expense"), None)

# 검증된 한글 영수증 픽스처 — 사업자번호·품목·합계 6,500원(신규 실제 LLM 추론 대상)
png = open("tests/fixtures/ocr/receipt_kr.png", "rb").read()
fid = requests.post(f"{BASE}/files", headers=H, files={"file": ("llm_receipt.png", png)}).json()["id"]
rj = requests.post(f"{BASE}/ocr/files/{fid}", headers=H).json()
print("OCR 대기 중...", flush=True)
ocr_ok = False
for _ in range(240):
    j = requests.get(f"{BASE}/ocr/jobs/{rj['id']}", headers=H).json()
    if j["status"] in ("completed", "partial", "failed"):
        ocr_ok = j["status"] in ("completed", "partial")
        break
    time.sleep(1)
check("실제 Tesseract OCR 완료", ocr_ok)

if ocr_ok:
    print("실제 LLM(qwen3:4b) 추론 중 — 수 분 소요...", flush=True)
    ra = requests.post(f"{BASE}/analysis/ocr-jobs/{rj['id']}", headers=H)
    aid = ra.json()["id"]
    a = None
    for _ in range(360):  # 최대 6분 — 저메모리 CPU 실측 88~109초 + 대기 여유
        a = requests.get(f"{BASE}/analysis/jobs/{aid}", headers=H).json()
        if a["status"] in ("completed", "review", "failed"):
            break
        time.sleep(1)
    check("실제 LLM 분석 완료", a and a["status"] in ("completed", "review"),
          a["status"] if a else "timeout")
    check("실제 LLM 사용 확인", a and a.get("provider") == "ollama", str((a or {}).get("provider")))

    if a and a["status"] in ("completed", "review"):
        rm = requests.post(f"{BASE}/mapping/analyses/{aid}", headers=H)
        check("매핑 생성", rm.status_code in (200, 201), rm.text[:120])
        if rm.status_code in (200, 201):
            mid = rm.json()["id"]
            rr0 = requests.post(f"{BASE}/reviews", headers=H, json={"mapping_id": mid})
            check("검토 생성", rr0.status_code == 201, rr0.text[:150])
            if rr0.status_code == 201:
                job = rr0.json()
                check("대상=b2c_transaction", job.get("target_code") == "b2c_transaction",
                      str(job.get("target_code")))
                # 사용자 수정 — LLM 추출과 무관하게 원본 확인 후 확정(계좌·분류·금액·날짜)
                edits = {"account_id": acc["id"], "category_id": exp_cat["id"] if exp_cat else None,
                         "amount": "6500", "type": "expense", "txn_date": "2026-12-15"}
                r = requests.patch(f"{BASE}/reviews/{job['id']}", headers=H,
                                   json={"edits": edits, "version": job["version"], "reason": "원문 확인"})
                check("사용자 수정", r.status_code == 200, r.text[:150])
                if r.status_code == 200:
                    job = r.json()
                    ra2 = requests.post(f"{BASE}/reviews/{job['id']}/approve", headers=H,
                                        json={"version": job["version"]})
                    check("승인", ra2.status_code == 200, ra2.text[:150])
                    if ra2.status_code == 200:
                        rr = requests.post(f"{BASE}/reviews/{job['id']}/register",
                                           headers={**H, "Idempotency-Key": f"llm-{ts}"},
                                           json={"version": ra2.json()["version"]})
                        check("실제 등록", rr.status_code == 200 and rr.json()["status"] == "registered",
                              rr.text[:200])
                        acc2 = requests.get(f"{BASE}/accounts/{acc['id']}", headers=H).json()
                        check("잔액 993,500(실제 LLM 흐름)", float(acc2.get("balance", -1)) == 993500.0,
                              f"bal={acc2.get('balance')}")
                        rg = requests.get(f"{BASE}/reviews/{job['id']}/registration", headers=H).json()
                        check("증빙 추적(파일·분석·매핑)", bool(rg.get("evidence", {}).get("file_id")))

passed = sum(1 for _, ok in results if ok)
print(f"\n=== 실제 LLM 전체 흐름: {passed}/{len(results)} PASS ===", flush=True)
sys.exit(0 if passed == len(results) else 1)
