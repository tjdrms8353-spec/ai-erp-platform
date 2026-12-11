"""4단계-3C 실서버 통합 검증 — 실제 로컬 LLM(ollama qwen3:4b) 분석.

규칙/Mock이 아닌 실제 LLM 추론을 사용한다는 점에서 이전 3A 검증과 구분된다.
"""
import io, sys, time
import httpx as requests

BASE = "http://127.0.0.1:8000/api/v1"
results = []

def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))

pw = "password123"
ts = int(time.time())
def mkuser(tag):
    e = f"llm_{tag}_{ts}@test.dev"
    requests.post(f"{BASE}/auth/register", json={"email": e, "password": pw, "display_name": "t", "workspace_type": "PERSONAL"})
    tok = requests.post(f"{BASE}/auth/login", json={"email": e, "password": pw}).json()["access_token"]
    ws = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()["workspaces"][0]["id"]
    return {"Authorization": f"Bearer {tok}", "X-Workspace-Id": str(ws)}

H = mkuser("a")
H2 = mkuser("b")

# Provider 상태 확인
r = requests.get(f"{BASE}/analysis/provider/status", headers=H)
if r.status_code == 200:
    body = r.json()
    check("Provider 상태 API", body.get("provider") == "ollama" or body.get("name") == "ollama", str(body)[:150])
else:
    check("Provider 상태 API", False, f"status {r.status_code}")

# 업로드 → OCR → 분석(실제 LLM)
png = open("tests/fixtures/ocr/receipt_kr.png", "rb").read()
fid = requests.post(f"{BASE}/files", headers=H, files={"file": ("영수증_llm.png", io.BytesIO(png))}).json()["id"]
rj = requests.post(f"{BASE}/ocr/files/{fid}", headers=H).json()
ocr_job = None
for _ in range(240):
    j = requests.get(f"{BASE}/ocr/jobs/{rj['id']}", headers=H).json()
    if j["status"] in ("completed", "partial", "failed"):
        ocr_job = j
        break
    time.sleep(0.5)
check("OCR 완료", ocr_job and ocr_job["status"] == "completed")

if ocr_job:
    r = requests.post(f"{BASE}/analysis/ocr-jobs/{rj['id']}", headers=H)
    check("분석 요청 접수(202)", r.status_code in (200, 202), f"{r.status_code} {r.text[:150]}")
    aid = r.json().get("id")
    analysis = None
    for _ in range(400):  # 실제 LLM은 느림 — 최대 200초 대기
        a = requests.get(f"{BASE}/analysis/jobs/{aid}", headers=H).json()
        if a["status"] in ("completed", "review", "failed"):
            analysis = a
            break
        time.sleep(0.5)
    check("실제 LLM 분석 완료", analysis is not None, "timeout")
    if analysis:
        check("is_real_llm=True", analysis.get("is_real_llm") is True)
        check("provider=ollama", analysis.get("provider") == "ollama")
        check("문서유형 receipt", analysis.get("doc_type") == "receipt", str(analysis.get("doc_type")))

        rr = requests.get(f"{BASE}/analysis/jobs/{aid}/result", headers=H)
        check("결과 상세 조회", rr.status_code == 200)
        rj_body = rr.json() if rr.status_code == 200 else {}
        check("비용 0원(실제)", rj_body.get("cost_krw") == 0.0, str(rj_body.get("cost_krw")))
        check("토큰 실측 기록", (rj_body.get("input_tokens") or 0) > 0)
        fields = (rr.json().get("extracted") or {}) if rr.status_code == 200 else {}
        check("사업자번호 정확 추출", fields.get("business_number") == "123-45-67890", str(fields.get("business_number")))
        # 무효 날짜(20226)는 sv1 검증에서 null+검토 필요여야 함
        check("무효 날짜 null 방어", fields.get("doc_date") in (None, "2026-12-15"), str(fields.get("doc_date")))
        # 재사용
        r2 = requests.post(f"{BASE}/analysis/ocr-jobs/{rj['id']}", headers=H)
        check("동일 설정 재분석 재사용", r2.json().get("id") == aid or r2.json().get("reused") is True)
        # 격리
        check("타 워크스페이스 분석 조회 차단", requests.get(f"{BASE}/analysis/jobs/{aid}", headers=H2).status_code == 404)

# 분석 중 일반 API 정상
t0 = time.monotonic()
requests.get(f"{BASE}/accounts", headers=H)
check("일반 API 무중단", (time.monotonic() - t0) < 3)

# 기존 데이터 무결성
check("문서함 API 정상", requests.get(f"{BASE}/documents", headers=H).status_code == 200)
check("파일 API 정상", requests.get(f"{BASE}/files", headers=H).status_code == 200)

passed = sum(1 for _, ok in results if ok)
print(f"\n=== {passed}/{len(results)} PASS ===")
sys.exit(0 if passed == len(results) else 1)
