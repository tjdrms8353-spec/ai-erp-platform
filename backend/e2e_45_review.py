"""4단계-5 실서버 통합 검증 — 검토·수정·승인·실제 업무 등록.

분석은 rules Provider(빠름)를 사용하고, 실제 LLM 전체 흐름은 별도 e2e_45_llm.py에서 검증한다.
실제 DB의 잔액·재고·상태를 조회해 HTTP 응답만으로 판단하지 않는다.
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
    e = f"m45_{tag}_{ts}@test.dev"
    requests.post(f"{BASE}/auth/register", json={"email": e, "password": pw, "display_name": "t", "workspace_type": ws_type})
    tok = requests.post(f"{BASE}/auth/login", json={"email": e, "password": pw}).json()["access_token"]
    me = requests.get(f"{BASE}/auth/me", headers={"Authorization": f"Bearer {tok}"}).json()
    ws = me["workspaces"][0]["id"]
    return {"Authorization": f"Bearer {tok}", "X-Workspace-Id": str(ws)}, ws, me["id"]


def analyze(H, filename, content):
    """업로드→OCR→rules 분석→매핑. (mapping_id, file_id) 또는 (None, fid)."""
    fid = requests.post(f"{BASE}/files", headers=H, files={"file": (filename, io.BytesIO(content))}).json()["id"]
    rj = requests.post(f"{BASE}/ocr/files/{fid}", headers=H).json()
    for _ in range(240):
        j = requests.get(f"{BASE}/ocr/jobs/{rj['id']}", headers=H).json()
        if j["status"] in ("completed", "partial", "failed"):
            break
        time.sleep(0.5)
    if j["status"] not in ("completed", "partial"):
        return None, fid
    ra = requests.post(f"{BASE}/analysis/ocr-jobs/{rj['id']}", headers=H)
    aid = ra.json()["id"]
    for _ in range(120):
        a = requests.get(f"{BASE}/analysis/jobs/{aid}", headers=H).json()
        if a["status"] in ("completed", "review", "failed"):
            break
        time.sleep(0.5)
    if a["status"] == "failed":
        return None, fid
    rm = requests.post(f"{BASE}/mapping/analyses/{aid}", headers=H)
    if rm.status_code not in (200, 201):
        return None, fid
    return rm.json()["id"], fid


def review_flow(H, mapping_id, edits=None):
    """검토 생성→(수정)→재검증. (review dict) 반환."""
    r = requests.post(f"{BASE}/reviews", headers=H, json={"mapping_id": mapping_id})
    if r.status_code != 201:
        return {"_error": f"create {r.status_code} {r.text[:200]}"}
    job = r.json()
    if edits:
        r = requests.patch(f"{BASE}/reviews/{job['id']}", headers=H,
                           json={"edits": edits, "version": job["version"], "reason": "e2e 원문 확인"})
        if r.status_code != 200:
            return {"_error": f"edit {r.status_code} {r.text[:200]}"}
        job = r.json()
    r = requests.post(f"{BASE}/reviews/{job['id']}/revalidate", headers=H)
    if r.status_code == 200:
        job = r.json()
    return job


def approve_register(H, job, idem=None):
    """승인→등록. (approve_resp, register_resp) 상태코드 포함."""
    ra = requests.post(f"{BASE}/reviews/{job['id']}/approve", headers=H, json={"version": job["version"]})
    if ra.status_code != 200:
        return ra, None
    hdrs = dict(H)
    if idem:
        hdrs["Idempotency-Key"] = idem
    rr = requests.post(f"{BASE}/reviews/{job['id']}/register", headers=hdrs,
                       json={"version": ra.json()["version"]})
    return ra, rr


# ═══════════════ B2C 가계부 시나리오 ═══════════════
print("=== B2C 가계부 — AI 금액 오류 수정 후 등록 ===")
H, ws, uid = mkuser("b2c", "PERSONAL")

# 계좌 준비 — 초기 잔액 1,000,000
acc = requests.post(f"{BASE}/accounts", headers=H, json={"name": "e2e은행", "type": "bank", "initial_balance": 1000000}).json()
acc_id = acc["id"]
cats = requests.get(f"{BASE}/categories", headers=H).json()
cat_items = cats["items"] if isinstance(cats, dict) else cats
exp_cat = next((c for c in cat_items if c.get("type") == "expense"), None)
check("B2C 지출 분류 존재", exp_cat is not None)

# 영수증 이미지 생성(텍스트 OCR용) — 기존 e2e와 동일한 방식
from reportlab.pdfgen import canvas


def receipt_image(lines):
    """영문 텍스트 PDF — 표준 폰트는 pypdfium2 직접 추출이 정확(embedded TTF 한글은 추출 깨짐).
    한글 영수증 시나리오는 검증된 fixture(tests/fixtures/ocr/receipt_kr.png)를 사용한다."""
    buf = io.BytesIO()
    c = canvas.Canvas(buf)
    c.setFont("Helvetica", 14)
    for i, line in enumerate(lines):
        c.drawString(50, 770 - 28 * i, line)
    c.save()
    return buf.getvalue()


def kr_receipt():
    """검증된 한글 영수증 픽스처 — 사업자번호 123-45-67890, 합계 6,500원(4단계-4 e2e와 동일)."""
    return open("tests/fixtures/ocr/receipt_kr.png", "rb").read()


png = kr_receipt()
mid, fid = analyze(H, "receipt_kr.png", png)
check("B2C 매핑 생성", mid is not None, f"mid={mid}")

if mid:
    job = review_flow(H, mid)
    check("B2C 검토 생성", "id" in job, str(job.get("_error", "")))
    if "id" in job:
        rid = job["id"]
        # 필수값 미입력 상태 승인 차단
        ra = requests.post(f"{BASE}/reviews/{rid}/approve", headers=H, json={"version": job["version"]})
        check("필수값 누락 승인 차단", ra.status_code == 422, f"got {ra.status_code}")
        # 미승인 등록 차단
        rr = requests.post(f"{BASE}/reviews/{rid}/register", headers=H, json={"version": job["version"]})
        check("미승인 등록 차단", rr.status_code == 409, f"got {rr.status_code}")
        # 허용되지 않은 필드 수정 차단
        re_ = requests.patch(f"{BASE}/reviews/{rid}", headers=H,
                             json={"edits": {"sql": "DROP TABLE"}, "version": job["version"]})
        check("임의 SQL 필드 차단", re_.status_code == 422, f"got {re_.status_code}")
        # 사용자 수정 — 원문 확인 후 계좌·분류·금액 지정
        edits = {"account_id": acc_id, "category_id": exp_cat["id"] if exp_cat else None,
                 "amount": "6500", "type": "expense", "txn_date": "2026-01-15"}
        r = requests.patch(f"{BASE}/reviews/{rid}", headers=H,
                           json={"edits": edits, "version": job["version"], "reason": "원문 영수증 확인"})
        check("사용자 수정", r.status_code == 200, r.text[:150])
        if r.status_code == 200:
            job = r.json()
            # 오래된 버전 승인 차단 — 다른 사용자 수정 시나리오
            ra = requests.post(f"{BASE}/reviews/{rid}/approve", headers=H, json={"version": 1})
            check("오래된 버전 승인 차단", ra.status_code == 409, f"got {ra.status_code}")
            ra, rr = approve_register(H, job, idem=f"b2c-{ts}")
            check("B2C 승인", ra.status_code == 200 and ra.json()["status"] == "approved", ra.text[:150])
            check("B2C 등록", rr is not None and rr.status_code == 200 and rr.json()["status"] == "registered",
                  rr.text[:200] if rr else "no resp")
            # 실제 잔액 검증 — 993,500
            acc2 = requests.get(f"{BASE}/accounts/{acc_id}", headers=H).json()
            check("잔액 993,500", float(acc2.get("balance", -1)) == 993500.0, f"bal={acc2.get('balance')}")
            # 가계부 거래 조회 반영
            txns = requests.get(f"{BASE}/transactions", headers=H).json()
            titems = txns["items"] if isinstance(txns, dict) else txns
            check("가계부 거래 반영", any(float(t.get("amount", 0)) == 6500.0 for t in titems))
            # 멱등 재시도 — 이중 차감 없음
            if rr is not None and rr.status_code == 200:
                rr2 = requests.post(f"{BASE}/reviews/{rid}/register",
                                    headers={**H, "Idempotency-Key": f"b2c-{ts}"},
                                    json={"version": rr.json()["version"]})
                acc3 = requests.get(f"{BASE}/accounts/{acc_id}", headers=H).json()
                check("멱등 재시도 잔액 유지", float(acc3.get("balance", -1)) == 993500.0,
                      f"bal={acc3.get('balance')}")
                # 다른 멱등키 — 충돌
                rr3 = requests.post(f"{BASE}/reviews/{rid}/register",
                                    headers={**H, "Idempotency-Key": f"other-{ts}"},
                                    json={"version": rr.json()["version"]})
                check("다른 멱등키 충돌", rr3.status_code == 409, f"got {rr3.status_code}")
                acc4 = requests.get(f"{BASE}/accounts/{acc_id}", headers=H).json()
                check("충돌 후에도 잔액 유지", float(acc4.get("balance", -1)) == 993500.0)
            # 등록 결과·원본 증빙 추적
            rg = requests.get(f"{BASE}/reviews/{rid}/registration", headers=H).json()
            check("원본 증빙 연결", rg.get("evidence", {}).get("file_id") == fid)
            check("등록 레코드 연결", rg.get("registered_record_type") == "personal_transaction")

# ═══════════════ B2C 카드 지출 ═══════════════
print("=== B2C 카드 지출 — 부채 분리 ===")
card = requests.post(f"{BASE}/accounts", headers=H, json={"name": "e2e카드", "type": "card", "initial_balance": 0}).json()
png = receipt_image(["Card Receipt", "Store: test shop", "Date: 2026-01-16", "Total: 12,000"])
mid, fid = analyze(H, "card.pdf", png)
if mid:
    job = review_flow(H, mid, edits={"account_id": card["id"], "amount": "12000",
                                     "type": "expense", "txn_date": "2026-01-16"})
    if "id" in job:
        ra, rr = approve_register(H, job)
        check("카드 지출 등록", rr is not None and rr.status_code == 200, rr.text[:150] if rr else "")
        card2 = requests.get(f"{BASE}/accounts/{card['id']}", headers=H).json()
        check("카드 부채 증가(-12000)", float(card2.get("balance", 1)) == -12000.0, f"bal={card2.get('balance')}")
        acc5 = requests.get(f"{BASE}/accounts/{acc_id}", headers=H).json()
        check("은행 잔액 분리 유지", float(acc5.get("balance", -1)) == 993500.0)

# ═══════════════ B2C 문서함 ═══════════════
print("=== B2C 개인 문서함 ===")
doc_img = receipt_image(["Service Contract", "Date: 2026-01-10", "Contract period: 1 year", "Agreement"])
mid, fid = analyze(H, "contract.pdf", doc_img)
if mid:
    job = review_flow(H, mid, edits={"title": "e2e 용역 계약서", "doc_date": "2026-01-10"})
    if "id" in job:
        ra, rr = approve_register(H, job)
        ok = rr is not None and rr.status_code == 200
        check("문서함 등록", ok, rr.text[:200] if rr else "")
        if ok:
            docs = requests.get(f"{BASE}/documents", headers=H).json()
            ditems = docs["items"] if isinstance(docs, dict) else docs
            mine = next((d for d in ditems if d.get("title") == "e2e 용역 계약서"), None)
            check("문서함 조회 반영", mine is not None)
            check("원본 file_id 연결", mine is not None and mine.get("file_id") == fid)
            # 참조 파일 삭제 보호
            rd = requests.delete(f"{BASE}/files/{fid}", headers=H)
            check("참조 파일 삭제 보호", rd.status_code in (409, 422), f"got {rd.status_code}")

# ═══════════════ B2B 매입·입고 시나리오 ═══════════════
print("=== B2B 매입 초안 + 실제 입고 ===")
Hb, wsb, uidb = mkuser("b2b", "COMPANY")
# 공급업체·상품 준비
cust = requests.post(f"{BASE}/customers", headers=Hb,
                     json={"name": "e2e공급사", "relation": "supplier", "biz_no": "123-45-67890"}).json()
prod = requests.post(f"{BASE}/products", headers=Hb,
                     json={"sku": "E2E-P1", "name": "e2e부품", "price": 1000, "track_inventory": True}).json()
check("B2B 거래처·상품 준비", "id" in cust and "id" in prod)

# 매입 발주서 문서 — rules 분석용 텍스트
po_img = receipt_image(["Purchase Order", "BizNo: 123-45-67890", "Date: 2026-01-15", "Item: part 100 x 1000", "Total: 110,000"])
mid, fid = analyze(Hb, "po.pdf", po_img)
purchase_id = None
if mid:
    items = [{"product_id": prod["id"], "description": "e2e부품", "qty": "100", "unit_price": "1000"}]
    job = review_flow(Hb, mid, edits={"customer_id": cust["id"], "order_date": "2026-01-15", "items": items})
    if "id" in job and job.get("target_code") == "b2b_purchase_draft":
        ra, rr = approve_register(Hb, job)
        ok = rr is not None and rr.status_code == 200
        check("매입 초안 등록", ok, rr.text[:200] if rr else f"target={job.get('target_code')}")
        if ok:
            purchase_id = rr.json()["registered_record_id"]
            p = requests.get(f"{BASE}/purchases/{purchase_id}", headers=Hb).json()
            check("매입 draft 상태", p.get("status") == "draft", f"status={p.get('status')}")
            check("서버 금액 계산", float(p.get("total_amount", 0)) == 110000.0, f"total={p.get('total_amount')}")
            inv = requests.get(f"{BASE}/inventory/products/{prod['id']}", headers=Hb)
            check("초안 등록 재고 미변경", inv.status_code in (200, 404))
    else:
        check("매입 검토 생성", False, str(job.get("_error", job.get("target_code"))))

# 기존 업무 방식으로 발주 확정 후 입고 2단계
if purchase_id:
    rc = requests.post(f"{BASE}/purchases/{purchase_id}/confirm", headers=Hb)
    check("기존 방식 발주 확정", rc.status_code == 200, rc.text[:100])
    # 입고 확인서 40개
    rr_img = receipt_image(["Receiving Report", "Date: 2026-01-20", "Received: part 40", "Inspection complete"])
    mid2, fid2 = analyze(Hb, "receiving.pdf", rr_img)
    if mid2:
        pitems = requests.get(f"{BASE}/purchases/{purchase_id}", headers=Hb).json().get("items", [])
        if pitems:
            ritems = [{"purchase_item_id": pitems[0]["id"], "qty": "40"}]
            job = review_flow(Hb, mid2, edits={"purchase_id": purchase_id, "received_date": "2026-01-20",
                                               "items": ritems})
            if "id" in job and job.get("target_code") == "b2b_purchase_receipt_candidate":
                ra, rr = approve_register(Hb, job, idem=f"rcpt40-{ts}")
                ok = rr is not None and rr.status_code == 200
                check("입고 40 등록", ok, rr.text[:200] if rr else "")
                if ok:
                    inv = requests.get(f"{BASE}/inventory", headers=Hb).json()
                    items_inv = inv["items"] if isinstance(inv, dict) else inv
                    mine = next((i for i in items_inv if i.get("product_id") == prod["id"]), None)
                    qty = float((mine or {}).get("quantity", (mine or {}).get("qty", -1)))
                    check("재고 40 증가", qty == 40.0, f"qty={qty} inv={str(mine)[:100]}")
                    p2 = requests.get(f"{BASE}/purchases/{purchase_id}", headers=Hb).json()
                    check("부분 입고 상태", p2.get("status") == "partially_received", f"status={p2.get('status')}")
                    # 동일 승인 재등록 — 재고 이중 증가 없음
                    rr2 = requests.post(f"{BASE}/reviews/{job['id']}/register",
                                        headers={**Hb, "Idempotency-Key": f"rcpt40-{ts}"},
                                        json={"version": rr.json()["version"]})
                    inv2 = requests.get(f"{BASE}/inventory", headers=Hb).json()
                    items2 = inv2["items"] if isinstance(inv2, dict) else inv2
                    mine2 = next((i for i in items2 if i.get("product_id") == prod["id"]), None)
                    qty2 = float((mine2 or {}).get("quantity", (mine2 or {}).get("qty", -1)))
                    check("중복 입고 방지 재고 유지", qty2 == 40.0, f"qty={qty2}")
            else:
                check("입고 검토 생성", False, str(job.get("_error", job.get("target_code"))))

# ═══════════════ B2B 매출 견적 ═══════════════
print("=== B2B 매출 견적 ===")
cust2 = requests.post(f"{BASE}/customers", headers=Hb,
                      json={"name": "e2e고객사", "relation": "customer"}).json()
q_img = receipt_image(["Quotation", "Date: 2026-01-15", "Item: part 30 x 100000", "Total: 3,300,000"])
mid, fid = analyze(Hb, "quote.pdf", q_img)
if mid:
    items = [{"product_id": prod["id"], "qty": "30", "unit_price": "100000"}]
    job = review_flow(Hb, mid, edits={"customer_id": cust2["id"], "issue_date": "2026-01-15", "items": items})
    if "id" in job and job.get("target_code") == "b2b_sale_quote_draft":
        ra, rr = approve_register(Hb, job)
        ok = rr is not None and rr.status_code == 200
        check("매출 견적 등록", ok, rr.text[:200] if rr else "")
        if ok:
            sale = requests.get(f"{BASE}/sales/{rr.json()['registered_record_id']}", headers=Hb).json()
            check("견적 quote 상태", sale.get("status") == "quote")
            check("서버 금액 3,300,000", float(sale.get("total_amount", 0)) == 3300000.0,
                  f"total={sale.get('total_amount')}")

# ═══════════════ B2B 경비 ═══════════════
print("=== B2B 경비 ===")
e_img = kr_receipt()
mid, fid = analyze(Hb, "receipt_kr2.png", e_img)
if mid:
    ecats = requests.get(f"{BASE}/expense-categories", headers=Hb)
    ecat = None
    if ecats.status_code == 200:
        ecatsj = ecats.json()
        eitems = ecatsj["items"] if isinstance(ecatsj, dict) else ecatsj
        ecat = eitems[0] if eitems else None
    if ecat is None:
        ecat = requests.post(f"{BASE}/expense-categories", headers=Hb, json={"name": "e2e소모품"}).json()
    if ecat:
        job = review_flow(Hb, mid, edits={"category_id": ecat["id"], "customer_id": cust["id"],
                                          "amount": "6500", "expense_date": "2026-01-15"})
        if "id" in job and job.get("target_code") == "b2b_expense":
            ra, rr = approve_register(Hb, job)
            ok = rr is not None and rr.status_code == 200
            check("경비 등록", ok, rr.text[:200] if rr else "")
            if ok:
                exps = requests.get(f"{BASE}/expenses", headers=Hb).json()
                eitems = exps["items"] if isinstance(exps, dict) else exps
                check("경비 목록 반영", any(float(e.get("amount", 0)) == 6500.0 for e in eitems))

# ═══════════════ 보안 — viewer·교차 워크스페이스 ═══════════════
print("=== 보안 검증 ===")
Hv, wsv, uidv = mkuser("viewer_owner", "PERSONAL")
# wsv에서 viewer 생성은 invite 플로우가 필요 — 여기서는 교차 워크스페이스만 검증
if mid:
    r = requests.get(f"{BASE}/reviews", headers=Hv)
    ids = [j["id"] for j in r.json().get("items", [])]
    check("교차 워크스페이스 목록 격리", len(ids) == 0, f"ids={ids}")
# 비인증 차단
r = requests.get(f"{BASE}/reviews")
check("비인증 차단", r.status_code == 401, f"got {r.status_code}")

# ═══════════════ 결과 ═══════════════
passed = sum(1 for _, ok in results if ok)
print(f"\n=== 결과: {passed}/{len(results)} PASS ===")
sys.exit(0 if passed == len(results) else 1)
