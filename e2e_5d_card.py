import json, time, urllib.request, urllib.error
BASE = 'http://localhost:8000/api/v1'
def raw(m, p, b=None, t=None, ws=None, idem=None):
    data = json.dumps(b).encode() if b is not None else None
    r = urllib.request.Request(BASE + p, data=data, method=m)
    r.add_header('Content-Type', 'application/json')
    if t: r.add_header('Authorization', 'Bearer ' + t)
    if ws: r.add_header('X-Workspace-Id', str(ws))
    if idem: r.add_header('Idempotency-Key', idem)
    try:
        with urllib.request.urlopen(r) as x: return x.status, json.loads(x.read() or b'null')
    except urllib.error.HTTPError as e: return e.code, json.loads(e.read() or b'null')

s, tok = raw('POST', '/auth/login', {'email': 'e2e5d-1796198786@t.com', 'password': 'test1234!'})
at = tok['access_token']
s, wl = raw('GET', '/workspaces', t=at)
ws = wl[0]['id']
def bcall(m, p, b=None, idem=None): return raw(m, p, b, t=at, ws=ws, idem=idem)

results = []
def check(name, cond, detail=''):
    results.append((name, cond))
    print(('PASS ' if cond else 'FAIL ') + name + ((' | ' + detail) if not cond else ''))

s, accs = bcall('GET', '/accounts')
card = next((a for a in accs if a['type'] == 'card'), None)
if not card:
    s, card = bcall('POST', '/accounts', {'name': 'E2E카드', 'type': 'card', 'initial_balance': '0'})
cid = card['id']
check('C1. 카드 계좌 존재', cid is not None)

s, cats = bcall('GET', '/categories')
exp = next(c for c in cats if c['type'] == 'expense')
RUN = str(int(time.time()))
s, tx = bcall('POST', '/transactions', {'account_id': cid, 'category_id': exp['id'], 'txn_date': '2026-02-10', 'type': 'expense', 'amount': '150000'}, idem='5dc-' + RUN)
s, summ = bcall('GET', '/accounts/balance-summary')
cardtot = float(summ['card_balance_total'])
asset = float(summ['asset_total'])
check('C2. 카드 지출 15만 -> 카드 15만·자산 미포함', cardtot == 150000 and asset == 1910000, f'card={cardtot} asset={asset}')

s, _ = bcall('PATCH', f"/transactions/{tx['id']}", {'amount': '120000'})
s, summ = bcall('GET', '/accounts/balance-summary')
check('C3. 카드 수정 12만 반영', float(summ['card_balance_total']) == 120000, summ['card_balance_total'])

s, _ = bcall('DELETE', f"/transactions/{tx['id']}")
s, summ = bcall('GET', '/accounts/balance-summary')
check('C4. 카드 취소 시 0 복구', float(summ['card_balance_total']) == 0, summ['card_balance_total'])

# 비활성 계좌 차단
s, accs2 = bcall('GET', '/accounts')
inact = next((a for a in accs2 if a['name'] == '비활성용'), None)
if not inact:
    s, inact = bcall('POST', '/accounts', {'name': '비활성용', 'type': 'bank', 'initial_balance': '0'})
    bcall('PATCH', f"/accounts/{inact['id']}", {'is_active': False})
s, err = bcall('POST', '/transactions', {'account_id': inact['id'], 'txn_date': '2026-02-11', 'type': 'expense', 'amount': '1000'}, idem='5di-' + RUN)
check('B1. 비활성 계좌 신규 거래 차단', s in (400, 409, 422), f's={s} {str(err)[:100]}')

# 격리
email2 = f'iso-{int(time.time())}@t.com'
raw('POST', '/auth/register', {'email': email2, 'password': 'test1234!', 'display_name': 'B', 'workspace_type': 'PERSONAL', 'workspace_name': 'B개인'})
s, tok2 = raw('POST', '/auth/login', {'email': email2, 'password': 'test1234!'})
at2 = tok2['access_token']
s, wl2 = raw('GET', '/workspaces', t=at2)
ws2 = wl2[0]['id']
foreign_aid = accs[0]['id']
s, err = raw('POST', '/transactions', {'account_id': foreign_aid, 'txn_date': '2026-02-11', 'type': 'expense', 'amount': '1000'}, t=at2, ws=ws2, idem='5dx-' + RUN)
check('D1. 타 워크스페이스 계좌 참조 차단', s in (400, 403, 404, 409, 422), f's={s}')
s, accs_x = raw('GET', '/accounts', t=at2, ws=ws2)
check('D2. 타 사용자 계좌 미노출', isinstance(accs_x, list) and len(accs_x) == 0, f'n={len(accs_x) if isinstance(accs_x, list) else "?"}')

passed = sum(1 for _, c in results if c)
print(f'=== 카드/격리: PASS {passed} / FAIL {len(results) - passed} ===')
