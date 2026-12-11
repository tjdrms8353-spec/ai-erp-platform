"""3단계-5F B2B 전체 통합+예외 시나리오 — 실서버 API 직접 호출. 실행: .venv/Scripts/python.exe e2e_5f_b2b_scenario.py"""
import json
import sys
import time
import urllib.request
import urllib.error
import uuid
from datetime import date, timedelta

BASE = 'http://localhost:8000'
passed, failed = [], []

def check(name, ok, detail=''):
    (passed if ok else failed).append(name)
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" — {detail}" if detail and not ok else ''))

def req(method, path, body=None, token=None, ws=None, headers=None):
    from urllib.parse import quote
    url = BASE + quote(path, safe='/:?=&%')
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header('Content-Type', 'application/json')
    if token: r.add_header('Authorization', f'Bearer {token}')
    if ws: r.add_header('X-Workspace-Id', str(ws))
    for k, v in (headers or {}).items(): r.add_header(k, v)
    try:
        with urllib.request.urlopen(r) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try: return e.code, json.loads(raw)
        except Exception: return e.code, {}

def setup_user(ws_type, name):
    email = f'e2e5f-{uuid.uuid4().hex[:8]}@t.com'
    req('POST', '/api/v1/auth/register', {
        'email': email, 'password': 'Test1234!', 'display_name': 'E2E',
        'workspace_type': ws_type, 'workspace_name': name,
    })
    st, login = req('POST', '/api/v1/auth/login', {'email': email, 'password': 'Test1234!'})
    t = login['access_token']
    st, wss = req('GET', '/api/v1/workspaces', None, t)
    return t, wss[0]['id'], email

today = date.today().isoformat()

# ═══ COMPANY 워크스페이스 전체 업무 흐름 ═══
t, ws, _ = setup_user('COMPANY', 'E2F회사')
check('B1 COMPANY 워크스페이스 준비', bool(t and ws))

# ── 기초 데이터 ──
st, cust = req('POST', '/api/v1/customers', {'name': 'E2F고객사', 'relation': 'customer'}, t, ws)
check('B2 고객사 등록', st == 201, str(st))
st, supp = req('POST', '/api/v1/customers', {'name': 'E2F공급사', 'relation': 'supplier'}, t, ws)
check('B3 공급업체 등록', st == 201, str(st))
st, both = req('POST', '/api/v1/customers', {'name': 'E2F겸용', 'relation': 'both'}, t, ws)
check('B4 겸용 거래처 등록', st == 201, str(st))
st, prod = req('POST', '/api/v1/products', {
    'sku': 'E2F-P1', 'name': 'E2F상품', 'price': 100000, 'cost': 50000, 'track_inventory': True,
}, t, ws)
check('B5 재고관리 상품 등록', st == 201, f'{st} {str(prod)[:100]}')
st, svc = req('POST', '/api/v1/products', {
    'sku': 'E2F-S1', 'name': 'E2F서비스', 'price': 50000, 'track_inventory': False,
}, t, ws)
check('B6 재고미관리 서비스 상품 등록', st == 201, str(st))
pid, svid = prod.get('id'), svc.get('id')

# ── 매입 및 재고 증가 ──
st, inv0 = req('GET', f'/api/v1/inventory/{pid}', None, t, ws)
qty0 = sum(float(i.get('quantity', 0)) for i in inv0) if isinstance(inv0, list) else 0
check('B7 초기 재고 0', qty0 == 0, f'qty={qty0}')

st, po = req('POST', '/api/v1/purchases', {
    'customer_id': supp['id'], 'order_date': today,
    'items': [{'product_id': pid, 'qty': 100, 'unit_price': 50000}],
}, t, ws)
check('B8 발주 100개 등록', st == 201, f'{st} {str(po)[:150]}')
poid = po.get('id')
poitem = po['items'][0]['id'] if po.get('items') else None

st, poc = req('POST', f'/api/v1/purchases/{poid}/confirm', {}, t, ws)
check('B9 발주 확정', st == 200 and poc.get('status') == 'ordered', f'{st} {poc.get("status")}')

st, inv1 = req('GET', f'/api/v1/inventory/{pid}', None, t, ws)
qty1 = sum(float(i.get('quantity', 0)) for i in inv1) if isinstance(inv1, list) else 0
check('B10 확정 후 재고 0 유지', qty1 == 0, f'qty={qty1}')

st, r1 = req('POST', f'/api/v1/purchases/{poid}/receipts', {
    'received_date': today, 'items': [{'purchase_item_id': poitem, 'qty': 40}],
}, t, ws)
check('B11 1차 부분 입고 40', st == 201, str(st))
st, inv2 = req('GET', f'/api/v1/inventory/{pid}', None, t, ws)
qty2 = sum(float(i.get('quantity', 0)) for i in inv2) if isinstance(inv2, list) else 0
check('B12 재고 40 확인', qty2 == 40, f'qty={qty2}')

st, r2 = req('POST', f'/api/v1/purchases/{poid}/receipts', {
    'received_date': today, 'items': [{'purchase_item_id': poitem, 'qty': 60}],
}, t, ws)
check('B13 2차 부분 입고 60', st == 201, str(st))
st, po2 = req('GET', f'/api/v1/purchases/{poid}', None, t, ws)
check('B14 전체 입고 완료 상태', po2.get('status') in ('received', 'completed', 'closed'), str(po2.get('status')))
st, inv3 = req('GET', f'/api/v1/inventory/{pid}', None, t, ws)
qty3 = sum(float(i.get('quantity', 0)) for i in inv3) if isinstance(inv3, list) else 0
check('B15 재고 100 확인', qty3 == 100, f'qty={qty3}')

# ── 매출 및 재고 차감 ──
st, sale = req('POST', '/api/v1/sales', {
    'customer_id': cust['id'], 'issue_date': today,
    'items': [{'product_id': pid, 'qty': 30, 'unit_price': 100000}],
}, t, ws)
check('B16 견적 30개 등록', st == 201, f'{st} {str(sale)[:150]}')
sid = sale.get('id')
check('B17 공급가액 300만', float(sale.get('supply_amount', 0)) == 3000000, str(sale.get('supply_amount')))
check('B18 부가세 30만', float(sale.get('tax_amount', 0)) == 300000, str(sale.get('tax_amount')))
check('B19 총액 330만', float(sale.get('total_amount', 0)) == 3300000, str(sale.get('total_amount')))

st, si = req('POST', f'/api/v1/sales/{sid}/issue', {}, t, ws)
check('B20 매출 확정(발행)', st == 200 and si.get('status') == 'issued', f'{st} {si.get("status")}')
st, inv4 = req('GET', f'/api/v1/inventory/{pid}', None, t, ws)
qty4 = sum(float(i.get('quantity', 0)) for i in inv4) if isinstance(inv4, list) else 0
check('B21 출고 전 재고 100 유지', qty4 == 100, f'qty={qty4}')

st, sh = req('POST', f'/api/v1/sales/{sid}/ship', {}, t, ws)
check('B22 출고 처리', st == 200, f'{st} {str(sh)[:120]}')
st, inv5 = req('GET', f'/api/v1/inventory/{pid}', None, t, ws)
qty5 = sum(float(i.get('quantity', 0)) for i in inv5) if isinstance(inv5, list) else 0
check('B23 재고 70 확인', qty5 == 70, f'qty={qty5}')

# ── 수금 및 미수금 ──
st, p1 = req('POST', f'/api/v1/sales/{sid}/payments', {
    'paid_date': today, 'amount': 1000000, 'method': '계좌이체',
}, t, ws)
check('B24 부분 수금 100만', st == 201, str(st))
st, sd = req('GET', f'/api/v1/sales/{sid}', None, t, ws)
check('B25 잔여 미수금 230만', float(sd.get('receivable_amount', sd.get('outstanding', -1))) == 2300000, str(sd)[:200])
check('B26 부분 입금 상태', sd.get('status') == 'partially_paid', str(sd.get('status')))

st, p2 = req('POST', f'/api/v1/sales/{sid}/payments', {
    'paid_date': today, 'amount': 2300000, 'method': '계좌이체',
}, t, ws)
check('B27 잔여 수금 230만', st == 201, str(st))
st, sd2 = req('GET', f'/api/v1/sales/{sid}', None, t, ws)
check('B28 미수금 0·수금 완료', float(sd2.get('receivable_amount', -1)) == 0 and sd2.get('status') == 'paid', f"{sd2.get('status')} recv={sd2.get('receivable_amount')}")
st, plist = req('GET', f'/api/v1/sales/{sid}/payments', None, t, ws)
check('B29 수금 이력 2건', isinstance(plist, list) and len(plist) == 2, str(len(plist) if isinstance(plist, list) else plist))
st, recv_cust = req('GET', '/api/v1/sales/receivables/by-customer', None, t, ws)
check('B30 거래처별 미수 집계 조회', st == 200, str(st))

# ── 재고 조정 및 경비 ──
st, adj = req('POST', '/api/v1/inventory/adjustments', {
    'product_id': pid, 'qty': 5, 'reason': 'E2F 수동 증가',
}, t, ws)
check('B31 수동 재고 증가 5', st == 201, f'{st} {str(adj)[:120]}')
st, inv6 = req('GET', f'/api/v1/inventory/{pid}', None, t, ws)
qty6 = sum(float(i.get('quantity', 0)) for i in inv6) if isinstance(inv6, list) else 0
check('B32 최종 재고 75 확인', qty6 == 75, f'qty={qty6}')
st, movs = req('GET', f'/api/v1/inventory/movements?size=100', None, t, ws)
mv_total = sum(float(m.get('qty', 0)) for m in movs.get('items', []) if m.get('product_id') == pid)
check('B33 변동 이력 합계 정합(100-30+5=75)', mv_total == 75, f'sum={mv_total}')

st, cats = req('GET', '/api/v1/expense-categories', None, t, ws)
cat_id = cats[0]['id'] if isinstance(cats, list) and cats else None
if not cat_id:
    st, nc = req('POST', '/api/v1/expense-categories', {'name': 'E2F경비분류'}, t, ws)
    cat_id = nc.get('id')
st, exp = req('POST', '/api/v1/expenses', {
    'category_id': cat_id, 'customer_id': supp['id'], 'expense_date': today, 'amount': 50000,
}, t, ws)
check('B34 거래처 연결 경비 등록', st == 201, f'{st} {str(exp)[:120]}')
if exp.get('id'):
    st, eu = req('PATCH', f"/api/v1/expenses/{exp['id']}", {'amount': 55000}, t, ws)
    check('B35 경비 수정', st == 200, str(st))
st, esum = req('GET', '/api/v1/expenses/summary', None, t, ws)
check('B36 경비 집계 조회', st == 200, str(st))

# ═══ 예외 및 정합성 ═══
# 초과 입고
st, po_x = req('POST', '/api/v1/purchases', {
    'customer_id': supp['id'], 'items': [{'product_id': pid, 'qty': 10, 'unit_price': 1000}],
}, t, ws)
req('POST', f"/api/v1/purchases/{po_x['id']}/confirm", {}, t, ws)
po_x_item = po_x['items'][0]['id']
st, over = req('POST', f"/api/v1/purchases/{po_x['id']}/receipts", {
    'received_date': today, 'items': [{'purchase_item_id': po_x_item, 'qty': 11}],
}, t, ws)
check('X1 초과 입고 차단', st in (400, 409, 422), str(st))

# 재고 부족 출고
st, sale_big = req('POST', '/api/v1/sales', {
    'customer_id': cust['id'], 'items': [{'product_id': pid, 'qty': 9999, 'unit_price': 100}],
}, t, ws)
req('POST', f"/api/v1/sales/{sale_big['id']}/issue", {}, t, ws)
st, shipbig = req('POST', f"/api/v1/sales/{sale_big['id']}/ship", {}, t, ws)
check('X2 재고 부족 출고 차단', st in (400, 409, 422), str(st))
st, inv7 = req('GET', f'/api/v1/inventory/{pid}', None, t, ws)
qty7 = sum(float(i.get('quantity', 0)) for i in inv7) if isinstance(inv7, list) else 0
check('X3 차단 후 재고 불변(75)', qty7 == 75, f'qty={qty7}')

# 음수 재고 조정(재고보다 큰 감소)
st, negadj = req('POST', '/api/v1/inventory/adjustments', {
    'product_id': pid, 'qty': -9999, 'reason': 'X테스트',
}, t, ws)
check('X4 음수 재고 조정 차단', st in (400, 409, 422), str(st))

# 초과 수금
st, over_pay = req('POST', f'/api/v1/sales/{sid}/payments', {
    'paid_date': today, 'amount': 100,
}, t, ws)
check('X5 완료 매출 추가 수금 차단', st in (400, 409, 422), str(st))

# 멱등키: 동일 키 재사용
idem = uuid.uuid4().hex
st, idem1 = req('POST', '/api/v1/inventory/adjustments', {
    'product_id': pid, 'qty': 1, 'reason': '멱등테스트',
}, t, ws, {'Idempotency-Key': idem})
st2, idem2 = req('POST', '/api/v1/inventory/adjustments', {
    'product_id': pid, 'qty': 1, 'reason': '멱등테스트',
}, t, ws, {'Idempotency-Key': idem})
st3, inv8 = req('GET', f'/api/v1/inventory/{pid}', None, t, ws)
qty8 = sum(float(i.get('quantity', 0)) for i in inv8) if isinstance(inv8, list) else 0
# 재고 75+1=76이어야 함(중복 처리 안 됨)
check('X6 멱등키 중복 요청 1회만 반영', qty8 == 76 and st in (200, 201), f'qty={qty8} st1={st} st2={st2}')

# 취소된 매출 후속 처리 차단
st, sale_c = req('POST', '/api/v1/sales', {
    'customer_id': cust['id'], 'items': [{'product_id': pid, 'qty': 1, 'unit_price': 100}],
}, t, ws)
req('POST', f"/api/v1/sales/{sale_c['id']}/issue", {}, t, ws)
req('POST', f"/api/v1/sales/{sale_c['id']}/cancel", {}, t, ws)
st, pay_c = req('POST', f"/api/v1/sales/{sale_c['id']}/payments", {'paid_date': today, 'amount': 110}, t, ws)
check('X7 취소 매출 수금 차단', st in (400, 409, 422), str(st))

# 잘못된 상태 전이 — draft 매출 출고
st, sale_d = req('POST', '/api/v1/sales', {
    'customer_id': cust['id'], 'items': [{'product_id': pid, 'qty': 1, 'unit_price': 100}],
}, t, ws)
st, ship_d = req('POST', f"/api/v1/sales/{sale_d['id']}/ship", {}, t, ws)
check('X8 미확정 매출 출고 차단', st in (400, 409, 422), str(st))

# 비활성 상품 신규 거래 차단
st, inact = req('POST', '/api/v1/products', {'sku': 'E2F-INACT', 'name': '비활성용', 'track_inventory': True}, t, ws)
req('PATCH', f"/api/v1/products/{inact['id']}", {'is_active': False}, t, ws)
st, inact_sale = req('POST', '/api/v1/sales', {
    'customer_id': cust['id'], 'items': [{'product_id': inact['id'], 'qty': 1, 'unit_price': 100}],
}, t, ws)
check('X9 비활성 상품 거래 차단', st in (400, 409, 422), str(st))

# 공급업체로 매출 차단
st, supp_sale = req('POST', '/api/v1/sales', {
    'customer_id': supp['id'], 'items': [{'product_id': pid, 'qty': 1, 'unit_price': 100}],
}, t, ws)
check('X10 공급업체 매출 차단', st in (400, 409, 422), str(st))

# 다른 워크스페이스 데이터 참조 차단
t2, ws2, _ = setup_user('COMPANY', 'E2F타회사')
st, xref = req('POST', '/api/v1/sales', {
    'customer_id': cust['id'], 'items': [{'product_id': pid, 'qty': 1, 'unit_price': 100}],
}, t2, ws2)
check('X11 타 워크스페이스 거래처 참조 차단', st in (400, 403, 404, 422), str(st))

# 재고 미관리+관리 혼합 매출
st, mixed = req('POST', '/api/v1/sales', {
    'customer_id': cust['id'],
    'items': [
        {'product_id': pid, 'qty': 1, 'unit_price': 100000},
        {'product_id': svid, 'qty': 1, 'unit_price': 50000},
    ],
}, t, ws)
check('X12 재고관리+미관리 혼합 매출', st == 201 and float(mixed.get('supply_amount', 0)) == 150000, f"{st} supply={mixed.get('supply_amount')}")
req('POST', f"/api/v1/sales/{mixed['id']}/issue", {}, t, ws)
st, sh2 = req('POST', f"/api/v1/sales/{mixed['id']}/ship", {}, t, ws)
st, inv9 = req('GET', f'/api/v1/inventory/{pid}', None, t, ws)
qty9 = sum(float(i.get('quantity', 0)) for i in inv9) if isinstance(inv9, list) else 0
check('X13 혼합 출고 시 관리상품만 차감(76-1=75)', st == 200 and qty9 == 75, f'st={st} qty={qty9}')

# ═══ SOLE_PROPRIETOR 동일 흐름 ═══
ts, wss_, _ = setup_user('SOLE_PROPRIETOR', 'E2F개인사업')
st, sc = req('POST', '/api/v1/customers', {'name': 'SP고객', 'relation': 'customer'}, ts, wss_)
st, sp = req('POST', '/api/v1/products', {'sku': 'SP-1', 'name': 'SP상품', 'price': 10000, 'track_inventory': True}, ts, wss_)
st, ss = req('POST', '/api/v1/sales', {
    'customer_id': sc.get('id'), 'items': [{'product_id': sp.get('id'), 'qty': 1, 'unit_price': 10000}],
}, ts, wss_)
check('S1 SOLE_PROPRIETOR 매출 흐름', st == 201, str(st))

print(f'\n결과: {len(passed)} PASS / {len(failed)} FAIL')
if failed:
    print('실패:', failed)
    sys.exit(1)
