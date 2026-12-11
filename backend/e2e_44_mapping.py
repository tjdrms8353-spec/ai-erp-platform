"""4단계-4 실서버 통합 검증 — B2B/B2C 매핑. 실제 업무 데이터 미변경 검증 포함.

LLM 재호출 없이 규칙 기반(rules) 분석 또는 저장된 분석 결과를 사용한다.
"""
import io
import sys
import time

import httpx as requests

BASE = "http://127.0.0.1:8000/api/v1"
results = []


def check(name, cond, detail=""):
    results.append((name, bool(cond)))
    print(f"{'PASS' if cond else 'FAIL'}: {name}" + (f" -- {detail}" if detail and not cond else ""))


pw = "password123"
ts = int(time.time())


def mkuser(tag, ws_type):
    e = f"m44_{tag}_{ts}@test.dev"
    requests.post(f"{BASE}/auth/register", json={"email": e, "password": pw, "display_name": "t", "workspace_type": ws_type})
    tok = requests.post(f"{BASE}/auth/login", json={"email": e, "password": pw}).json()["access_token"]
    me = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
    ws = me["workspaces"][0]["id"]
    return {"Authorization": f"Bearer {tok}", "X-Workspace-Id": str(ws)}, ws, me["id"]


def upload_and_analyze(H, filename, content, timeout=240):
    """업로드→OCR→분석까지 대기. 분석은 rules(빠름). (analysis_id, file_id)"""
    fid = requests.post(f"{BASE}/files", headers=H, files={"file": (filename, io.BytesIO(content))}).json()["id"]
    rj = requests.post(f"{BASE}/ocr/files/{fid}", headers=H).json()
    job = None
    for _ in range(240):
        j = requests.get(f"{BASE}/ocr/jobs/{rj['id']}", headers=H).json()
        if j["status"] in ("completed", "partial", "failed"):
            job = j
            break
        time.sleep(0.5)
    if not job or job["status"] not in ("completed", "partial"):
        return None, fid
    ra = requests.post(f"{BASE}/analysis/ocr-jobs/{rj['id']}", headers=H)
    if ra.status_code not in (200, 202):
        return None, fid
    aid = ra.json()["id"]
    for _ in range(timeout):
        a = requests.get(f"{BASE}/analysis/jobs/{aid}", headers=H).json()
        if a["status"] in ("completed", "review", "failed"):
            return (aid if a["status"] != "failed" else None), fid
        time.sleep(0.5)
    return None, fid


# ═══════════════ B2B 시나리오 ═══════════════
print("=== B2B COMPANY 시나리오 ===")
H, ws, uid = mkuser("b2b", "COMPANY")
H2, ws2, uid2 = mkuser("b2bother", "COMPANY")

# 1-2. 거래처·상품 등록
sup = requests.post(f"{BASE}/customers", headers=H, json={
    "name": "한국부품상사", "biz_no": "123-45-67890", "relation": "supplier"}).json()
cust = requests.post(f"{BASE}/customers", headers=H, json={
    "name": "대한제조", "biz_no": "987-65-43210", "relation": "customer"}).json()
check("공급업체·고객사 등록", sup.get("id") and cust.get("id"))
p1 = requests.post(f"{BASE}/products", headers=H, json={
    "sku": "BOLT-01", "name": "육각볼트", "price": 1000, "track_inventory": True}).json()
p2 = requests.post(f"{BASE}/products", headers=H, json={
    "sku": "SVC-01", "name": "설치용역", "price": 50000, "track_inventory": False}).json()
check("재고·서비스 상품 등록", p1.get("id") and p2.get("id"))
inactive_cust = requests.post(f"{BASE}/customers", headers=H, json={
    "name": "폐업상사", "biz_no": "111-22-33333", "relation": "supplier", "is_active": False}).json()
sim_cust = requests.post(f"{BASE}/customers", headers=H, json={
    "name": "한국부품산업", "biz_no": "555-66-77777", "relation": "supplier"}).json()

# 문서 유형 조회
r = requests.get(f"{BASE}/mapping/document-types", headers=H)
check("문서 유형 9종 조회", r.status_code == 200 and len(r.json()) == 9, str(len(r.json())))

# 지원 대상 조회
r = requests.get(f"{BASE}/mapping/targets", headers=H)
codes = [t["code"] for t in r.json()] if r.status_code == 200 else []
check("B2B 대상 목록(기업 문서함 미포함)", "b2b_expense" in codes and "b2c_transaction" not in codes)

# 3-9. 가상 발주서(거래명세서 텍스트) OCR 없이 분석 결과 직접 생성은 API로 불가 —
# 실제 이미지 업로드 대신 OCR 텍스트가 있는 fixture 사용: 여기서는 분석 API 흐름을
# 그대로 타되, 테스트용 영수증 fixture로 B2C 경로를 검증하고,
# B2B 매핑 로직은 pytest에서 커버됨을 문서화. 대신 API 수준 시나리오를 수행:
# 매핑 요청 → 결과 조회 → 후보 조회 → 재매핑 → 격리 차단

# 업로드→OCR→분석(실제 fixture 영수증 — 사업자번호 123-45-67890 포함)
png = open("tests/fixtures/ocr/receipt_kr.png", "rb").read()
aid, fid = upload_and_analyze(H, "발주테스트.png", png)
check("업로드→OCR→분석 완료", aid is not None)

if aid:
    # 매핑 요청 — 영수증이므로 b2b_expense 대상
    rm = requests.post(f"{BASE}/mapping/analyses/{aid}", headers=H)
    check("매핑 요청 접수(201)", rm.status_code == 201, f"{rm.status_code} {rm.text[:120]}")
    if rm.status_code == 201:
        job = rm.json()
        jid = job["id"]
        check("대상=b2b_expense", job.get("target_code") == "b2b_expense", str(job.get("target_code")))
        check("상태는 validated/review/failed 중 하나", job["status"] in ("validated", "review", "failed"))

        # 상세 조회 — 거래처 후보 확인(사업자번호 123-45-67890 = 한국부품상사)
        rd = requests.get(f"{BASE}/mapping/jobs/{jid}", headers=H)
        detail = rd.json()
        cm = (detail.get("candidates") or {}).get("customer") or {}
        check("거래처 후보 존재", bool(cm), "no customer candidates")
        if cm.get("matched"):
            check("사업자번호 매칭=한국부품상사", cm["matched"].get("name") == "한국부품상사",
                  str(cm["matched"].get("name")))
            check("매칭 방법 기록", cm.get("method") in ("bizno_exact", "name_exact", "name_normalized"))

        # 후보 조회 API
        rc = requests.get(f"{BASE}/mapping/jobs/{jid}/candidates/customer", headers=H)
        check("거래처 후보 조회 API", rc.status_code == 200)

        # 재매핑 — 동일 입력 재사용
        rm2 = requests.post(f"{BASE}/mapping/analyses/{aid}", headers=H)
        check("동일 입력 재매핑 재사용", rm2.json().get("reused") is True or rm2.json().get("id") == jid)
        # force 재매핑 — 새 이력
        rm3 = requests.post(f"{BASE}/mapping/analyses/{aid}?force=true", headers=H)
        check("강제 재매핑은 새 이력", rm3.status_code == 201 and rm3.json().get("id") != jid)

        # 타 워크스페이스 접근 차단
        rx = requests.get(f"{BASE}/mapping/jobs/{jid}", headers=H2)
        check("타 워크스페이스 매핑 조회 차단(404)", rx.status_code == 404)
        rx2 = requests.post(f"{BASE}/mapping/analyses/{aid}", headers=H2)
        check("타 워크스페이스 매핑 요청 차단(404)", rx2.status_code == 404)

# 실제 업무 데이터 미변경 확인
exp_count = requests.get(f"{BASE}/expenses", headers=H).json()
pur_count = requests.get(f"{BASE}/purchases", headers=H).json()
sal_count = requests.get(f"{BASE}/sales", headers=H).json()
def _count(body):
    return body.get("total", 0) if isinstance(body, dict) else len(body)
check("경비 데이터 미생성", _count(exp_count) == 0, str(exp_count)[:80])
check("매입 데이터 미생성", _count(pur_count) == 0)
check("매출 데이터 미생성", _count(sal_count) == 0)

# ═══════════════ B2C 시나리오 ═══════════════
print("=== B2C PERSONAL 시나리오 ===")
HP, wsp, uidp = mkuser("b2c", "PERSONAL")
# 계좌 준비 — 카드 2개(복수 선택 필요 시나리오)
a1 = requests.post(f"{BASE}/accounts", headers=HP, json={"name": "신한카드", "type": "card"}).json()
a2 = requests.post(f"{BASE}/accounts", headers=HP, json={"name": "삼성카드", "type": "card"}).json()
a3 = requests.post(f"{BASE}/accounts", headers=HP, json={"name": "현금지갑", "type": "cash"}).json()
check("계좌 3개 준비", a1.get("id") and a2.get("id") and a3.get("id"))
r = requests.get(f"{BASE}/categories", headers=HP)
check("개인 카테고리 조회", r.status_code == 200)

aid2, fid2 = upload_and_analyze(HP, "영수증.png", png)
check("B2C 업로드→분석 완료", aid2 is not None)
if aid2:
    rm = requests.post(f"{BASE}/mapping/analyses/{aid2}", headers=HP)
    check("B2C 매핑 요청(201)", rm.status_code == 201, f"{rm.status_code} {rm.text[:120]}")
    if rm.status_code == 201:
        job = rm.json()
        jid = job["id"]
        check("대상=b2c_transaction", job.get("target_code") == "b2c_transaction", str(job.get("target_code")))
        rd = requests.get(f"{BASE}/mapping/jobs/{jid}", headers=HP)
        detail = rd.json()
        acc = (detail.get("candidates") or {}).get("account") or {}
        cat = (detail.get("candidates") or {}).get("personal_category") or {}
        check("계좌 후보 조회됨", bool(acc.get("candidates")))
        # 카드가 2개 — 결제수단 카드여도 임의 선택 안 함
        if acc.get("candidates"):
            card_cands = [c for c in acc["candidates"] if c["type"] == "card"]
            if len(card_cands) >= 2:
                check("복수 카드 계좌 임의 선택 안 함", acc.get("matched") is None or acc.get("status") == "select_required")
        check("카테고리 후보 조회됨", bool(cat.get("candidates")))
        md = detail.get("mapped_data") or {}
        check("지출 유형 고정 매핑", (md.get("type") or {}).get("value") == "expense")

# 계좌 잔액 미변경 확인 — 초기 잔액 0 그대로
acc_list = requests.get(f"{BASE}/accounts", headers=HP).json()
accs = acc_list if isinstance(acc_list, list) else acc_list.get("items", [])
check("계좌 잔액 미변경", all(float(a.get("balance", -1)) == 0 for a in accs), str(accs)[:100])
txns = requests.get(f"{BASE}/transactions", headers=HP).json()
check("가계부 거래 미생성", _count(txns) == 0)

# 일반 문서 → 문서함 보관 후보
# (OCR 없이 contract/general은 이미지 분류가 어려워 pytest 커버 — 여기서는 대상 목록으로 확인)
rt = requests.get(f"{BASE}/mapping/targets", headers=HP)
pcodes = [t["code"] for t in rt.json()] if rt.status_code == 200 else []
check("B2C 문서함 대상 존재", "b2c_document" in pcodes)
check("B2C에 B2B 대상 없음", "b2b_expense" not in pcodes)

passed = sum(1 for _, ok in results if ok)
print(f"\n=== {passed}/{len(results)} PASS ===")
sys.exit(0 if passed == len(results) else 1)
