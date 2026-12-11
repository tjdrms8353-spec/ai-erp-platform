"""4단계-2 실서버 OCR 통합 검증."""
import io, sys, time
import httpx as requests

BASE = "http://127.0.0.1:8000/api/v1"
results = []

def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" — {detail}" if detail and not cond else ""))

pw = "password123"
ts = int(time.time())
def mkuser(tag, ws="PERSONAL"):
    e = f"ocr_{tag}_{ts}@test.dev"
    requests.post(f"{BASE}/auth/register", json={"email": e, "password": pw, "display_name": "t", "workspace_type": ws})
    tok = requests.post(f"{BASE}/auth/login", json={"email": e, "password": pw}).json()["access_token"]
    wsid = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()["workspaces"][0]["id"]
    return {"Authorization": f"Bearer {tok}", "X-Workspace-Id": str(wsid)}

H = mkuser("a")
H2 = mkuser("b")
HC = mkuser("c", "COMPANY")

png = open("tests/fixtures/ocr/receipt_kr.png", "rb").read()

# 1-3. 업로드 + OCR 요청
fid = requests.post(f"{BASE}/files", headers=H, files={"file": ("영수증.png", io.BytesIO(png))}).json()["id"]
r = requests.post(f"{BASE}/ocr/files/{fid}", headers=H)
check("OCR 요청 접수(202)", r.status_code == 202, r.text[:200])
jid = r.json().get("id")

# 4-7. 처리 대기 + 결과 — 실제 백그라운드 워커 검증
job = None
for _ in range(240):
    j = requests.get(f"{BASE}/ocr/jobs/{jid}", headers=H).json()
    if j["status"] in ("completed", "partial", "failed"):
        job = j
        break
    time.sleep(0.5)
check("실제 백그라운드 워커 처리 완료", job is not None, "timeout")
if job:
    check("한국어 OCR 완료 상태", job["status"] == "completed", job.get("error_detail"))
    txt = (job.get("full_text") or "").replace(" ", "")
    check("금액 6,500 추출", "6,500" in txt)
    check("사업자번호 추출", "123-45-67890" in txt)
    check("신뢰도 기록", job["confidence"] is not None and job["confidence"] > 50, str(job["confidence"]))
    check("엔진/버전 기록", job["engine"] == "tesseract" and job["engine_version"])

# 8-9. 중복 재사용
r2 = requests.post(f"{BASE}/ocr/files/{fid}", headers=H)
check("동일 설정 재요청 시 재사용", r2.json().get("reused") is True and r2.json()["id"] == jid)

# 10. 설정 변경 재처리
r3 = requests.post(f"{BASE}/ocr/files/{fid}?languages=kor", headers=H)
check("언어 변경 시 재처리(새 작업)", r3.json().get("reused") is not True and r3.json()["id"] != jid)

# 11. 텍스트 PDF 직접 추출
tpdf = open("tests/fixtures/ocr/text_doc.pdf", "rb").read()
pfid = requests.post(f"{BASE}/files", headers=H, files={"file": ("발주서.pdf", io.BytesIO(tpdf))}).json()["id"]
pj = requests.post(f"{BASE}/ocr/files/{pfid}", headers=H).json()
for _ in range(240):
    j = requests.get(f"{BASE}/ocr/jobs/{pj['id']}", headers=H).json()
    if j["status"] in ("completed", "failed"):
        break
    time.sleep(0.5)
check("텍스트 PDF 직접 추출(pdf_text)", j["pages"][0]["method"] == "pdf_text", str(j.get("pages")))
check("직접 추출 신뢰도 null", j["pages"][0]["confidence"] is None)
check("PO-2026-001 추출", "PO-2026-001" in (j.get("full_text") or ""))

# 12-13. 혼합 PDF
mpdf = open("tests/fixtures/ocr/mixed_doc.pdf", "rb").read()
mfid = requests.post(f"{BASE}/files", headers=H, files={"file": ("혼합.pdf", io.BytesIO(mpdf))}).json()["id"]
mj = requests.post(f"{BASE}/ocr/files/{mfid}", headers=H).json()
for _ in range(240):
    j = requests.get(f"{BASE}/ocr/jobs/{mj['id']}", headers=H).json()
    if j["status"] in ("completed", "partial", "failed"):
        break
    time.sleep(0.5)
methods = [p["method"] for p in j.get("pages", [])]
check("혼합 PDF 페이지별 방식(pdf_text+ocr)", methods == ["pdf_text", "ocr"], str(methods))

# 14. 페이지 초과 실패
opdf = open("tests/fixtures/ocr/over_limit.pdf", "rb").read()
ofid = requests.post(f"{BASE}/files", headers=H, files={"file": ("초과.pdf", io.BytesIO(opdf))}).json()["id"]
oj = requests.post(f"{BASE}/ocr/files/{ofid}", headers=H).json()
for _ in range(120):
    j = requests.get(f"{BASE}/ocr/jobs/{oj['id']}", headers=H).json()
    if j["status"] == "failed":
        break
    time.sleep(0.5)
check("페이지 초과 명확한 실패", j["error_code"] == "OCR_PAGE_LIMIT", j["status"])

# 15. 격리
check("타 워크스페이스 OCR 요청 차단", requests.post(f"{BASE}/ocr/files/{fid}", headers=H2).status_code == 404)
check("타 워크스페이스 결과 조회 차단", requests.get(f"{BASE}/ocr/jobs/{jid}", headers=H2).status_code == 404)
check("비인증 OCR 차단", requests.post(f"{BASE}/ocr/files/{fid}").status_code in (401, 403))

# 16. 처리 중 파일 삭제 보호(완료 참조)
check("OCR 참조 파일 삭제 보호(409)", requests.delete(f"{BASE}/files/{fid}", headers=H).status_code == 409)

# 17. COMPANY 워크스페이스
cfid = requests.post(f"{BASE}/files", headers=HC, files={"file": ("영수증.png", io.BytesIO(png))}).json()["id"]
check("COMPANY 워크스페이스 OCR 요청", requests.post(f"{BASE}/ocr/files/{cfid}", headers=HC).status_code == 202)

# 18. OCR 처리 중 일반 API 정상
t0 = time.monotonic()
requests.get(f"{BASE}/accounts", headers=H)
check("OCR 중 일반 API 정상 응답", (time.monotonic() - t0) < 3)

# 19. 기존 파일 API 회귀
check("파일 목록 API 정상", requests.get(f"{BASE}/files", headers=H).status_code == 200)
check("문서함 API 정상", requests.get(f"{BASE}/documents", headers=H).status_code == 200)

passed = sum(1 for _, ok in results if ok)
print(f"\n=== {passed}/{len(results)} PASS ===")
sys.exit(0 if passed == len(results) else 1)
