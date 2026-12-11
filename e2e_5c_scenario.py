"""3단계-5C 통합 시나리오 — 실제 서버(localhost:8000)+dev.db 대상 E2E 검증 스크립트."""
import json
import time
import urllib.request
import urllib.error

BASE = 'http://localhost:8000/api/v1'
PASS = []
FAIL = []


def check(name, cond, detail=''):
    (PASS if cond else FAIL).append(name)
    print(('PASS ' if cond else 'FAIL ') + name + (f' — {detail}' if detail and not cond else ''))


# 0. 회원가입 (COMPANY 워크스페이스 자동 생성)
email = f'e2e5c-{int(time.time())}@test.com'
RUN = str(int(time.time()))
def ik(k): return f'e2e-{RUN}-{k}'


def raw(method, path, body=None, token=None, ws=None, idem=None):
    url = BASE + path
    data = json.dumps(body).encode() if body is not None else None
    req = urllib.request.Request(url, data=data, method=method)
    req.add_header('Content-Type', 'application/json')
    if token:
        req.add_header('Authorization', f'Bearer {token}')
    if ws:
        req.add_header('X-Workspace-Id', str(ws))
    if idem:
        req.add_header('Idempotency-Key', idem)
    try:
        with urllib.request.urlopen(req) as r:
            return r.status, json.loads(r.read() or b'null')
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b'null')


s, u = raw('POST', '/auth/register', {
    'email': email, 'password': 'test1234!', 'display_name': 'E2E5C',
    'workspace_type': 'COMPANY', 'workspace_name': 'E2E기업'})
assert s == 201, f'register failed: {u}'
s, tok = raw('POST', '/auth/login', {'email': email, 'password': 'test1234!'})
at = tok['access_token']
s, ws_list = raw('GET', '/workspaces', token=at)
ws = ws_list[0]['id']
print('workspace:', ws, ws_list[0].get('type'))


def bcall(method, path, body=None, idem=None):
    return raw(method, path, body, token=at, ws=ws, idem=idem)


def stock(pid):
    s, inv = bcall('GET', f'/inventory/{pid}')
    return sum(float(i['quantity']) for i in inv) if isinstance(inv, list) else 0


# 1. 거래처 등록
s, cust = bcall('POST', '/customers', {'name': 'E2E고객사', 'type': 'corp', 'relation': 'customer'})
s2, supp = bcall('POST', '/customers', {'name': 'E2E공급사', 'type': 'corp', 'relation': 'supplier'})
check('1. 고객사/공급업체 등록', s == 201 and s2 == 201, f'{s}/{s2} {cust if s != 201 else ""}{supp if s2 != 201 else ""}')

# 2. 재고 관리 상품 — 초기 재고 0
s, prod = bcall('POST', '/products', {
    'sku': f'E2E-{int(time.time())}', 'name': 'E2E상품', 'price': '100000',
    'cost': '50000', 'track_inventory': True, 'safety_stock': 0})
pid = prod['id']
check('2. 상품 등록·초기 재고 0', s == 201 and stock(pid) == 0, f'stock={stock(pid)}')

# 3. 발주 100개
s, po = bcall('POST', '/purchases', {
    'customer_id': supp['id'], 'order_date': '2026-02-01',
    'items': [{'product_id': pid, 'qty': '100', 'unit_price': '50000'}]})
check('3. 발주서 작성', s == 201, str(po)[:200])
if s != 201:
    print('발주 실패:', po)
    raise SystemExit(1)
poid = po['id']
item_id = po['items'][0]['id']

# 4. 발주 확정 — 재고 유지
s, po2 = bcall('POST', f'/purchases/{poid}/confirm')
check('4. 발주 확정 후 재고 0 유지', stock(pid) == 0 and po2.get('status') == 'ordered',
      f'stock={stock(pid)} st={po2.get("status")}')

# 5. 1차 입고 40
s, rc = bcall('POST', f'/purchases/{poid}/receipts',
              {'received_date': '2026-02-02', 'items': [{'purchase_item_id': item_id, 'qty': '40'}]}, idem=ik('rc1'))
check('5. 1차 입고 40 → 재고 40', s == 201 and stock(pid) == 40, f'stock={stock(pid)} status={s}')

# 6. 멱등키 재시도 중복 방지
s2, rc2 = bcall('POST', f'/purchases/{poid}/receipts',
                {'received_date': '2026-02-02', 'items': [{'purchase_item_id': item_id, 'qty': '40'}]}, idem=ik('rc1'))
check('6. 동일 멱등키 재시도 중복 입고 방지', stock(pid) == 40, f'stock={stock(pid)} dupstatus={s2}')

# 7. 초과 입고 차단
s, err = bcall('POST', f'/purchases/{poid}/receipts',
               {'received_date': '2026-02-02', 'items': [{'purchase_item_id': item_id, 'qty': '999'}]}, idem=ik('rc-over'))
check('7. 초과 입고 차단', s in (400, 409, 422), f'status={s} body={err}')

# 8. 2차 입고 60 → 전체 완료
s, rc3 = bcall('POST', f'/purchases/{poid}/receipts',
               {'received_date': '2026-02-03', 'items': [{'purchase_item_id': item_id, 'qty': '60'}]}, idem=ik('rc2'))
s, pod = bcall('GET', f'/purchases/{poid}')
check('8. 전체 입고 완료·재고 100', stock(pid) == 100 and pod['status'] == 'received',
      f'stock={stock(pid)} st={pod["status"]}')

# 9. 매출 30개@10만 — 서버 금액 계산
s, sale = bcall('POST', '/sales', {
    'customer_id': cust['id'], 'issue_date': '2026-02-05',
    'items': [{'product_id': pid, 'qty': '30', 'unit_price': '100000'}]})
if s != 201:
    print('매출 실패:', sale)
    raise SystemExit(1)
check('9. 공급300만/부가세30만/합계330만 서버 계산',
      sale['supply_amount'] == '3000000.00' and sale['tax_amount'] == '300000.00' and sale['total_amount'] == '3300000.00',
      f"{sale.get('supply_amount')}/{sale.get('tax_amount')}/{sale.get('total_amount')}")
said = sale['id']

# 10. 매출 확정 — 재고 유지
s, _ = bcall('POST', f'/sales/{said}/issue')
check('10. 매출 확정 후 재고 100 유지', stock(pid) == 100, f'stock={stock(pid)}')

# 11. 출고 → 재고 70
s, shipped = bcall('POST', f'/sales/{said}/ship', idem=ik('ship1'))
check('11. 출고 후 재고 70', stock(pid) == 70, f'stock={stock(pid)} status={s}')

# 12. 재출고 차단
s, err = bcall('POST', f'/sales/{said}/ship', idem=ik('ship2'))
check('12. 재출고 차단', s in (400, 409, 422), f'status={s}')

# 13. 1차 수금 100만 → 잔여 230만 부분 입금
s, pay1 = bcall('POST', f'/sales/{said}/payments',
                {'paid_date': '2026-02-06', 'amount': '1000000', 'method': 'bank'}, idem=ik('pay1'))
s, sd = bcall('GET', f'/sales/{said}')
check('13. 부분 입금·잔여 230만', sd['status'] == 'partially_paid' and sd['receivable_amount'] == '2300000.00',
      f"{sd['status']}/{sd['receivable_amount']} paystatus={s if not isinstance(s, int) else s}")

# 14. 초과 수금 차단
s, err = bcall('POST', f'/sales/{said}/payments',
               {'paid_date': '2026-02-06', 'amount': '99999999', 'method': 'bank'}, idem=ik('pay-over'))
check('14. 초과 수금 차단', s in (400, 409, 422), f'status={s}')

# 15. 멱등키 재사용 중복 수금 방지
s, dup = bcall('POST', f'/sales/{said}/payments',
               {'paid_date': '2026-02-06', 'amount': '1000000', 'method': 'bank'}, idem=ik('pay1'))
s, sd = bcall('GET', f'/sales/{said}')
check('15. 동일 멱등키 수금 중복 방지', sd['receivable_amount'] == '2300000.00', f"balance={sd['receivable_amount']}")

# 16. 2차 수금 230만 → 완료
s, pay2 = bcall('POST', f'/sales/{said}/payments',
                {'paid_date': '2026-02-07', 'amount': '2300000', 'method': 'bank'}, idem=ik('pay2'))
s, sd = bcall('GET', f'/sales/{said}')
check('16. 수금 완료·잔여 0', sd['status'] == 'paid' and sd['receivable_amount'] == '0.00', f"{sd['status']}/{sd['receivable_amount']}")

# 17. 수동 조정 +5 → 75
s, adj = bcall('POST', '/inventory/adjustments',
               {'product_id': pid, 'qty': '5', 'reason': 'E2E 실사 오차 정정'}, idem=ik('adj1'))
check('17. 수동 조정 후 재고 75', stock(pid) == 75, f'stock={stock(pid)} adjstatus={s}')

# 18. 변동 이력
s, movs = bcall('GET', '/inventory/movements?size=50')
cnt = len(movs.get('items', []))
check('18. 재고 변동 이력 기록(입고2+출고1+조정1)', cnt >= 4, f'count={cnt}')

# 19. 잘못된 역할 — 공급업체로 매출 차단
s, err = bcall('POST', '/sales', {
    'customer_id': supp['id'], 'issue_date': '2026-02-05',
    'items': [{'product_id': pid, 'qty': '1', 'unit_price': '100'}]})
check('19. 공급업체로 매출 등록 차단', s in (400, 409, 422), f'status={s}')

# 20. 재고 미관리 상품 — 출고 가능, 변동 이력 없음
s, svc_prod = bcall('POST', '/products', {
    'sku': f'E2ESVC-{int(time.time())}', 'name': 'E2E서비스', 'price': '50000', 'track_inventory': False})
s, sale2 = bcall('POST', '/sales', {
    'customer_id': cust['id'], 'issue_date': '2026-02-05',
    'items': [{'product_id': svc_prod['id'], 'qty': '2', 'unit_price': '50000'}]})
if s == 201:
    bcall('POST', f"/sales/{sale2['id']}/issue")
    s3, ship2 = bcall('POST', f"/sales/{sale2['id']}/ship", idem=ik('ship-svc'))
    s, movs2 = bcall('GET', '/inventory/movements?size=100')
    svc_movs = [m for m in movs2.get('items', []) if m.get('product_id') == svc_prod['id']]
    check('20. 미관리 상품 출고 가능·변동 이력 없음', len(svc_movs) == 0 and s3 == 200,
          f'movs={len(svc_movs)} shipstatus={s3} body={str(ship2)[:120]}')
else:
    check('20. 미관리 상품 매출', False, str(sale2)[:150])

# 21. 비활성 상품 신규 거래 차단
s, inact = bcall('POST', '/products', {
    'sku': f'E2EINA-{int(time.time())}', 'name': 'E2E비활성', 'price': '1000', 'track_inventory': True})
s, inact = bcall('PATCH', f"/products/{inact['id']}", {
    'sku': inact['sku'], 'name': 'E2E비활성', 'price': '1000', 'is_active': False, 'track_inventory': True})
s, err = bcall('POST', '/sales', {
    'customer_id': cust['id'], 'issue_date': '2026-02-05',
    'items': [{'product_id': inact['id'], 'qty': '1', 'unit_price': '1000'}]})
check('21. 비활성 상품 신규 매출 차단', s in (400, 409, 422), f'status={s}')

# 22. 재고 부족 출고 차단 — 재고 75인데 80개 출고 시도
s, sale3 = bcall('POST', '/sales', {
    'customer_id': cust['id'], 'issue_date': '2026-02-05',
    'items': [{'product_id': pid, 'qty': '80', 'unit_price': '100000'}]})
if s == 201:
    bcall('POST', f"/sales/{sale3['id']}/issue")
    s2, err = bcall('POST', f"/sales/{sale3['id']}/ship", idem=ik('ship-short'))
    check('22. 재고 부족 출고 차단', s2 in (400, 409, 422), f'status={s2} {str(err)[:100]}')
    # 정리 — 취소
    bcall('POST', f"/sales/{sale3['id']}/cancel")
else:
    check('22. 재고 부족 출고 차단(사전검증)', s in (400, 409, 422), f'status={s}')

print()
print(f'=== 결과: PASS {len(PASS)} / FAIL {len(FAIL)} ===')
if FAIL:
    print('실패 항목:', FAIL)
