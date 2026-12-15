# -*- coding: utf-8 -*-
import json, time, uuid, sys, io
import httpx
B = "https://ai-erp-platform.onrender.com"
c = httpx.Client(base_url=B, timeout=90.0)
tag = uuid.uuid4().hex[:6]
em = f"test-op2-{tag}@example.com"
c.post("/api/v1/auth/register", json={"email": em, "password": "Test1234!x", "display_name": "[TEST]ops2"})
tok = c.post("/api/v1/auth/login", json={"email": em, "password": "Test1234!x"}).json().get("access_token")
h = {"Authorization": f"Bearer {tok}"}
ws = c.post("/api/v1/workspaces", json={"name": f"[TEST]사업{tag}", "type": "SOLE_PROPRIETOR"}, headers=h).json()
h["X-Workspace-Id"] = str(ws.get("id"))
out = []
def rec(n, ok, d=""):
    out.append(("PASS " if ok else "FAIL ") + n + " " + d)
def ask(cid, q, wait=40):
    r = c.post(f"/api/v1/assistant/conversations/{cid}/ask", headers=h, json={"content": q})
    if r.status_code != 201:
        return None
    aid = r.json().get("assistant_message", {}).get("id")
    for _ in range(wait):
        time.sleep(3)
        items = c.get(f"/api/v1/assistant/conversations/{cid}/messages", headers=h).json()
        items = items if isinstance(items, list) else items.get("items", [])
        a = [m for m in items if m.get("id") == aid]
        if a and a[0]["status"] in ("completed", "failed"):
            return a[0]
    return None
# 배포 감지 — 답변 템플릿 신형식 여부로 판별
ps = c.get("/api/v1/assistant/provider/status", headers=h).json()
if ps.get("provider") != "gemini":
    print("DEPLOY_PENDING"); sys.exit(2)
# 데이터 준비 — 올바른 페이로드
cust = c.post("/api/v1/customers", headers=h, json={"name": f"[TEST]가상상사{tag}"}).json()
sr = c.post("/api/v1/sales", headers=h, json={"customer_id": cust.get("id"), "items": [{"description": "가상품", "qty": 2, "unit_price": 30000}]})
rec("매출생성(수정페이로드)", sr.status_code in (200, 201), str(sr.status_code))
if sr.status_code in (200, 201):
    sid = sr.json().get("id")
    c.post(f"/api/v1/sales/{sid}/confirm", headers=h)
    c.post(f"/api/v1/sales/{sid}/issue", headers=h)
cid = c.post("/api/v1/assistant/conversations", headers=h, json={}).json().get("id")
# 질문 3종
deployed = False
for q, nm in [("이번달 매출 얼마야?", "매출질문"), ("현재 미수금은 얼마야?", "미수금질문"), ("현재 재고 현황을 알려줘.", "재고질문")]:
    fin = ask(cid, q)
    if not fin:
        rec(nm, False, "timeout"); continue
    body = fin.get("content", "")
    leak = any(x in body for x in ("b2b_", "b2c_", "_amount", "paid_date", "total_amount"))
    if "기준으로 조회했습니다" in body:
        deployed = True
    rec(nm, fin["status"] == "completed" and not leak, f"{fin['status']} leak={leak} {body[:40]}")
if not deployed:
    print("DEPLOY_PENDING"); sys.exit(2)
# 금액 표시
fin2 = ask(cid, "이번달 매출 얼마야?", 15)
if fin2:
    rec("금액표시", ",000원" in fin2.get("content", "") or "원" in fin2.get("content", ""), fin2.get("content", "")[:60].replace(chr(10), " "))
# 쓰기 — 사용자 실패 질문
fin3 = ask(cid, "테스트상사라는 거래처를 등록해줘.")
rec("거래처등록제안응답", bool(fin3) and fin3["status"] == "completed", (fin3 or {}).get("status", "timeout"))
time.sleep(3)
props = c.get("/api/v1/assistant/proposals", headers=h).json()
plist = props if isinstance(props, list) else props.get("items", [])
pend = [p for p in plist if isinstance(p, dict) and p.get("status") == "pending_approval"]
rec("제안생성", len(pend) > 0, f"{len(pend)}건")
before = c.get("/api/v1/customers", headers=h).json()
nb = len(before if isinstance(before, list) else before.get("items", []))
rec("승인전미변경", nb == 1, f"{nb}")
if pend:
    p0 = pend[0]
    ap = c.post(f"/api/v1/assistant/proposals/{p0['id']}/approve", headers=h, json={"expected_version": p0.get("version", 1)})
    fresh = c.get(f"/api/v1/assistant/proposals/{p0['id']}", headers=h).json()
    ex = c.post(f"/api/v1/assistant/proposals/{p0['id']}/execute", headers=h, json={"confirm": True, "expected_version": fresh.get("version", 2)})
    after = c.get("/api/v1/customers", headers=h).json()
    na = len(after if isinstance(after, list) else after.get("items", []))
    rec("승인후등록", ex.status_code in (200, 201) and na == 2, f"ex={ex.status_code} n={na}")
    ex2 = c.post(f"/api/v1/assistant/proposals/{p0['id']}/execute", headers=h, json={"confirm": True, "expected_version": fresh.get("version", 2)})
    after2 = c.get("/api/v1/customers", headers=h).json()
    na2 = len(after2 if isinstance(after2, list) else after2.get("items", []))
    rec("중복실행방지", na2 == 2, f"n={na2}")
# OCR — 가상 한국어 문서
try:
    png = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000d49444154789c626001000000ffff03000006000557bfabd40000000049454e44ae426082")
    up = c.post("/api/v1/files", headers=h, files={"file": ("test.png", io.BytesIO(png), "image/png")})
    rec("파일업로드", up.status_code in (200, 201), str(up.status_code))
    if up.status_code in (200, 201):
        fid = up.json().get("id")
        oj = c.post("/api/v1/ocr/jobs", headers=h, json={"uploaded_file_id": fid})
        rec("OCR작업접수", oj.status_code in (200, 201, 202), str(oj.status_code))
except Exception as e:
    rec("OCR", False, str(e)[:50])
fails = [x for x in out if x.startswith("FAIL")]
print(chr(10).join(out))
print(f"TOTAL {len(out)} FAIL {len(fails)}")
