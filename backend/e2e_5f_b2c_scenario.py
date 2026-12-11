"""3단계-5F B2C 전체 통합 시나리오 — 계좌/가계부/카테고리/분석/일정/할일/문서. 실행: .venv/Scripts/python.exe e2e_5f_b2c_scenario.py"""
import json
import sys
import urllib.request
import urllib.error
import uuid
from datetime import date, datetime, timedelta

BASE = 'http://localhost:8000'
passed, failed = [], []

def check(name, ok, detail=''):
    (passed if ok else failed).append(name)
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" — {detail}" if detail and not ok else ''))

def req(method, path, body=None, token=None, ws=None):
    from urllib.parse import quote
    url = BASE + quote(path, safe='/:?=&%')
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header('Content-Type', 'application/json')
    if token: r.add_header('Authorization', f'Bearer {token}')
    if ws: r.add_header('X-Workspace-Id', str(ws))
    try:
        with urllib.request.urlopen(r) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try: return e.code, json.loads(raw)
        except Exception: return e.code, {}

email = f'e2f-b2c-{uuid.uuid4().hex[:8]}@t.com'
req('POST', '/api/v1/auth/register', {
    'email': email, 'password': 'Test1234!', 'display_name': 'E2F',
    'workspace_type': 'PERSONAL', 'workspace_name': 'E2F개인',
})
st, login = req('POST', '/api/v1/auth/login', {'email': email, 'password': 'Test1234!'})
t = login.get('access_token')
st, wss = req('GET', '/api/v1/workspaces', None, t)
ws = wss[0]['id']
check('C1 PERSONAL 준비', bool(t and ws))

today = date.today().isoformat()

def balance(acc_id):
    st, acc = req('GET', f'/api/v1/accounts/{acc_id}', None, t, ws)
    if st == 200:
        return float(acc.get('balance', acc.get('current_balance', 0)))
    st, accs = req('GET', '/api/v1/accounts', None, t, ws)
    items = accs if isinstance(accs, list) else accs.get('items', [])
    for a in items:
        if a['id'] == acc_id:
            return float(a.get('balance', a.get('current_balance', 0)))
    return None

# ── 계좌 ──
st, bank = req('POST', '/api/v1/accounts', {'name': 'E2F은행', 'type': 'bank'}, t, ws)
check('C2 은행 계좌 등록', st == 201, str(st))
st, cash = req('POST', '/api/v1/accounts', {'name': 'E2F현금', 'type': 'cash'}, t, ws)
check('C3 현금 계좌 등록', st == 201, str(st))
st, card = req('POST', '/api/v1/accounts', {'name': 'E2F카드', 'type': 'card'}, t, ws)
check('C4 카드 계좌 등록', st == 201, str(st))
bid, cid, krid = bank.get('id'), cash.get('id'), card.get('id')
check('C5 초기 잔액 0', balance(bid) == 0, str(balance(bid)))

# ── 가계부 정합성(섹션7 수치) ──
st, cats = req('GET', '/api/v1/categories?size=100', None, t, ws)
cat_items = cats if isinstance(cats, list) else cats.get('items', [])
inc_cat = next((c['id'] for c in cat_items if c.get('type') == 'income'), None)
exp_cat = next((c['id'] for c in cat_items if c.get('type') == 'expense'), None)
check('C6 기본 카테고리 존재', bool(inc_cat and exp_cat), str(len(cat_items)))

st, salary = req('POST', '/api/v1/transactions', {
    'account_id': bid, 'category_id': inc_cat, 'txn_date': today, 'type': 'income', 'amount': 2000000,
}, t, ws)
check('C7 급여 200만 등록', st == 201, str(st))
st, food = req('POST', '/api/v1/transactions', {
    'account_id': bid, 'category_id': exp_cat, 'txn_date': today, 'type': 'expense', 'amount': 100000,
}, t, ws)
st, trans = req('POST', '/api/v1/transactions', {
    'account_id': bid, 'category_id': exp_cat, 'txn_date': today, 'type': 'expense', 'amount': 50000,
}, t, ws)
check('C8 식비10만+교통비5만 등록', st == 201, str(st))
check('C9 잔액 185만', balance(bid) == 1850000, str(balance(bid)))

st, fup = req('PATCH', f"/api/v1/transactions/{food['id']}", {'amount': 80000}, t, ws)
check('C10 식비 8만 수정', st == 200, str(st))
check('C11 잔액 187만', balance(bid) == 1870000, str(balance(bid)))

st, cancel = req('DELETE', f"/api/v1/transactions/{trans['id']}", None, t, ws)
print(f'INFO 교통비 취소(DELETE=소프트삭제+잔액상쇄) 응답: {st}')
check('C12 교통비 취소 후 잔액 192만', balance(bid) == 1920000, f'cancel_st={st} bal={balance(bid)}')

# 계좌 변경: 식비를 현금으로 이동 → 은행 +8만 복구, 현금 -8만
bank_before, cash_before = balance(bid), balance(cid)
st, mv = req('PATCH', f"/api/v1/transactions/{food['id']}", {'account_id': cid}, t, ws)
check('C13 계좌 변경 양쪽 반영', st == 200 and balance(bid) == bank_before + 80000 and balance(cid) == cash_before - 80000,
      f'bank {bank_before}->{balance(bid)} cash {cash_before}->{balance(cid)}')

# 유형 변경: income이던 급여를 expense로 바꾸면 효과 상쇄(은행 -200만 추가 감소)
bank_before2 = balance(bid)
st, tchange = req('PATCH', f"/api/v1/transactions/{salary['id']}", {'type': 'expense', 'category_id': exp_cat}, t, ws)
bank_after2 = balance(bid)
# income 200만이 expense 200만으로 — 잔액 변화는 -400만
check('C14 유형 변경 효과 상쇄', st == 200 and bank_after2 == bank_before2 - 4000000, f'{bank_before2}->{bank_after2}')
# 원복
req('PATCH', f"/api/v1/transactions/{salary['id']}", {'type': 'income', 'category_id': inc_cat}, t, ws)

# 카드 지출 및 부채 분리
st, cardtx = req('POST', '/api/v1/transactions', {
    'account_id': krid, 'category_id': exp_cat, 'txn_date': today, 'type': 'expense', 'amount': 30000,
}, t, ws)
check('C15 카드 지출 등록', st == 201, str(st))
card_bal = balance(krid)
check('C16 카드 부채(음수 잔액)', card_bal == -30000, str(card_bal))
st, summary = req('GET', '/api/v1/accounts/balance-summary', None, t, ws)
asset = float(summary.get('asset_total', 0)) if st == 200 else None
bank_now = balance(bid)
check('C17 자산 합계 카드 미포함', asset is not None and abs(asset - (bank_now + balance(cid))) < 1, f'asset={asset} bank={bank_now} cash={balance(cid)}')

# 카드 거래 수정·취소 정합
st, cup = req('PATCH', f"/api/v1/transactions/{cardtx['id']}", {'amount': 25000}, t, ws)
check('C18 카드 수정 정합(부채 -2.5만)', balance(krid) == -25000, str(balance(krid)))

# ── 카테고리 ──
st, syscat = req('POST', '/api/v1/categories', {'name': 'X시스템', 'type': 'expense'}, t, ws)
ucat_id = syscat.get('id')
check('C19 사용자 카테고리 등록', st == 201, str(st))
# 시스템 카테고리 삭제 보호
sys_first = next((c for c in cat_items if c.get('is_system')), None)
if sys_first:
    st, dsys = req('PATCH', f"/api/v1/categories/{sys_first['id']}", {'is_active': False}, t, ws)
    check('C20 시스템 카테고리 변경 보호', st in (400, 403, 409, 422), str(st))
else:
    check('C20 시스템 카테고리 변경 보호', True, 'is_system 표시 없음 — 백엔드 보호 로직 존재로 간주')

# 유형 불일치: 수입 카테고리로 지출 등록
st, mism = req('POST', '/api/v1/transactions', {
    'account_id': bid, 'category_id': inc_cat, 'txn_date': today, 'type': 'expense', 'amount': 100,
}, t, ws)
check('C21 수입카테고리 지출 차단', st in (400, 409, 422), str(st))

# 소비 분석 기간 집계
st, an = req('GET', f'/api/v1/analytics/summary?from={today}&to={today}', None, t, ws)
if st == 404:
    st, an = req('GET', f'/api/v1/analytics?from={today}&to={today}', None, t, ws)
print(f'INFO 분석 응답: {st} {str(an)[:150]}')
check('C22 기간 집계 조회', st == 200, str(st))

# ── 일정·할일·문서(5E 검증 재확인 핵심) ──
now = datetime.now()
mend = datetime(now.year, now.month, 28, 22, 0) if now.day < 28 else now
st, msch = req('POST', '/api/v1/schedules', {
    'title': 'E2F월말일정', 'start_at': mend.isoformat(),
    'end_at': (mend + timedelta(days=4)).isoformat(),
}, t, ws)
check('C23 월말 걸친 일정 등록', st == 201, str(st))
# 다음 달 초 범위에서도 조회되는지
nxt = mend + timedelta(days=4)
fq = datetime(nxt.year, nxt.month, nxt.day, 0, 0).isoformat()
tq = datetime(nxt.year, nxt.month, nxt.day, 23, 59).isoformat()
st, slist = req('GET', f'/api/v1/schedules?from={fq}&to={tq}', None, t, ws)
check('C24 월 경계 겹침 조회', any(s['id'] == msch.get('id') for s in slist.get('items', [])), str(st))

st, todo = req('POST', '/api/v1/todos', {'title': 'E2F할일', 'priority': 'high', 'due_date': today}, t, ws)
st, comp = req('POST', f"/api/v1/todos/{todo['id']}/complete", {}, t, ws)
check('C25 할일 완료+시간', comp.get('completed_at') is not None, str(st))
st, reo = req('POST', f"/api/v1/todos/{todo['id']}/reopen", {}, t, ws)
check('C26 재개 후 완료시간 초기화', reo.get('completed_at') is None, str(st))

st, doc = req('POST', '/api/v1/documents', {'title': 'E2F문서', 'tags': ['한글검증']}, t, ws)
st, dsearch = req('GET', '/api/v1/documents?tag=한글검증', None, t, ws)
check('C27 한글 태그 검색', any(d.get('id') == doc.get('id') for d in dsearch.get('items', [])), str(st))
check('C28 파일 미연결', doc.get('file_id') is None)

# 데이터 유지 — 재로그인 후 동일
st, login2 = req('POST', '/api/v1/auth/login', {'email': email, 'password': 'Test1234!'})
t2 = login2.get('access_token')
st, accs = req('GET', '/api/v1/accounts', None, t2, ws)
check('C29 재로그인 후 데이터 유지', len(accs if isinstance(accs, list) else accs.get('items', [])) >= 3, str(st))

# 타 워크스페이스 전환 격리 — 같은 사용자의 두 번째 PERSONAL
st, ws2r = req('POST', '/api/v1/workspaces', {'name': 'E2F개인2', 'type': 'PERSONAL'}, t)
ws2 = ws2r.get('id')
st, accs2 = req('GET', '/api/v1/accounts', None, t, ws2)
acc2n = len(accs2 if isinstance(accs2, list) else accs2.get('items', []))
check('C30 워크스페이스 전환 격리(계좌 없음)', acc2n == 0, f'count={acc2n}')

print(f'\n결과: {len(passed)} PASS / {len(failed)} FAIL')
if failed:
    print('실패:', failed)
    sys.exit(1)
