"""4단계-1 실서버 통합 검증 — 업로드/다운로드/SHA-256/격리/문서함 연결."""
import hashlib, io, sys, time
import httpx as requests

BASE = "http://127.0.0.1:8000/api/v1"
results = []

def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" — {detail}" if detail and not cond else ""))

email = f"files_{int(time.time())}@test.dev"
pw = "password123"
r = requests.post(f"{BASE}/auth/register", json={"email": email, "password": pw, "display_name": "파일검증", "workspace_type": "PERSONAL"})
tok = requests.post(f"{BASE}/auth/login", json={"email": email, "password": pw}).json()["access_token"]
ws = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()["workspaces"][0]["id"]
H = {"Authorization": f"Bearer {tok}", "X-Workspace-Id": str(ws)}

# 제2 사용자(격리 검증)
email2 = f"files2_{int(time.time())}@test.dev"
requests.post(f"{BASE}/auth/register", json={"email": email2, "password": pw, "display_name": "타인", "workspace_type": "PERSONAL"})
tok2 = requests.post(f"{BASE}/auth/login", json={"email": email2, "password": pw}).json()["access_token"]
ws2 = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {tok2}"}).json()["workspaces"][0]["id"]
H2 = {"Authorization": f"Bearer {tok2}", "X-Workspace-Id": str(ws2)}

png = open("tests/fixtures/files/receipt_sample.png", "rb").read()
pdf = open("tests/fixtures/files/purchase_order_sample.pdf", "rb").read()

# 1. 업로드
r = requests.post(f"{BASE}/files", headers=H, files={"file": ("영수증_테스트.png", io.BytesIO(png))})
check("정상 PNG 업로드(한글 파일명)", r.status_code == 201, r.text[:150])
fid = r.json()["id"] if r.status_code == 201 else None
check("응답에 내부 경로 미노출", fid and "storage_key" not in r.json() and "path" not in r.json())

# 2. 다운로드 SHA-256 일치
r = requests.get(f"{BASE}/files/{fid}/download", headers=H)
check("다운로드 성공", r.status_code == 200)
check("SHA-256 무결성 일치", hashlib.sha256(r.content).hexdigest() == hashlib.sha256(png).hexdigest())
check("보안 헤더(nosniff)", r.headers.get("x-content-type-options") == "nosniff")
check("공개 캐싱 방지", "no-store" in r.headers.get("cache-control", ""))
check("한글 파일명 Content-Disposition", "UTF-8''" in r.headers.get("content-disposition", ""))

# 3. 중복 재사용
r = requests.post(f"{BASE}/files", headers=H, files={"file": ("다른이름.png", io.BytesIO(png))})
check("동일 내용 중복 감지·재사용", r.json().get("duplicate") is True and r.json()["id"] == fid)

# 4. 미리보기
r = requests.get(f"{BASE}/files/{fid}/preview", headers=H)
check("이미지 미리보기(CSP 격리)", r.status_code == 200 and "default-src" in r.headers.get("content-security-policy", ""))

# 5. PDF 업로드 + 미리보기 차단 정책
r = requests.post(f"{BASE}/files", headers=H, files={"file": ("가상발주서.pdf", io.BytesIO(pdf))})
pid = r.json()["id"] if r.status_code == 201 else None
check("정상 PDF 업로드", pid is not None, r.text[:150])
r = requests.get(f"{BASE}/files/{pid}/preview", headers=H)
check("PDF 미리보기 정책 차단(다운로드만)", r.status_code == 422)

# 6. 격리: 타 워크스페이스 접근 차단
check("타 워크스페이스 상세 차단", requests.get(f"{BASE}/files/{fid}", headers=H2).status_code == 404)
check("타 워크스페이스 다운로드 차단", requests.get(f"{BASE}/files/{fid}/download", headers=H2).status_code == 404)
check("타 워크스페이스 삭제 차단", requests.delete(f"{BASE}/files/{fid}", headers=H2).status_code == 404)
check("타 워크스페이스 목록 비노출", requests.get(f"{BASE}/files", headers=H2).json()["total"] == 0)

# 7. 비인증 차단
check("비인증 업로드 차단", requests.post(f"{BASE}/files", files={"file": ("a.png", io.BytesIO(png))}).status_code in (401, 403))
check("비인증 다운로드 차단", requests.get(f"{BASE}/files/{fid}/download").status_code in (401, 403))

# 8. 위장/손상 파일 차단
fake = open("tests/fixtures/files/fake.png", "rb").read()
r = requests.post(f"{BASE}/files", headers=H, files={"file": ("fake.png", io.BytesIO(fake))})
check("시그니처 위장 차단", r.status_code == 422 and r.json().get("code") == "SIGNATURE_MISMATCH")
corrupt = open("tests/fixtures/files/corrupt.pdf", "rb").read()
r = requests.post(f"{BASE}/files", headers=H, files={"file": ("corrupt.pdf", io.BytesIO(corrupt))})
check("손상 PDF 차단", r.status_code == 422)
r = requests.post(f"{BASE}/files", headers=H, files={"file": ("empty.png", io.BytesIO(b""))})
check("빈 파일 차단", r.status_code == 422)

# 9. 문서함 연결 + 참조 보호
r = requests.post(f"{BASE}/documents", headers=H, json={"title": "검증 문서", "file_id": fid})
check("개인 문서 파일 연결", r.status_code in (200, 201), r.text[:200])
doc_id = r.json()["id"] if r.status_code in (200, 201) else None
r = requests.delete(f"{BASE}/files/{fid}", headers=H)
check("참조 중 파일 삭제 보호(409)", r.status_code == 409)
r = requests.post(f"{BASE}/documents", headers=H2, json={"title": "타인 파일", "file_id": fid})
check("교차 워크스페이스 파일 연결 차단", r.status_code == 403)
if doc_id:
    requests.delete(f"{BASE}/documents/{doc_id}", headers=H)
    r = requests.delete(f"{BASE}/files/{fid}", headers=H)
    check("참조 해제 후 삭제 가능", r.status_code == 204)
    check("삭제 후 다운로드 차단", requests.get(f"{BASE}/files/{fid}/download", headers=H).status_code == 404)

# 10. 목록 검색/필터/페이지네이션
r = requests.get(f"{BASE}/files?ext=pdf", headers=H).json()
check("형식 필터", all(i["extension"] == "pdf" for i in r["items"]))
r = requests.get(f"{BASE}/files?q=발주서", headers=H).json()
check("한글 검색", r["total"] >= 1)

# 11. 기존 API 회귀 스모크
check("B2C 계좌 API 정상", requests.get(f"{BASE}/accounts", headers=H).status_code == 200)
check("B2C 문서함 API 정상", requests.get(f"{BASE}/documents", headers=H).status_code == 200)

passed = sum(1 for _, ok in results if ok)
print(f"\n=== {passed}/{len(results)} PASS ===")
sys.exit(0 if passed == len(results) else 1)
