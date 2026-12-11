"""3단계-5E 실서버 시나리오 — 일정·할 일·문서함 CRUD/검증/격리. 실행: .venv/Scripts/python.exe e2e_5e_scenario.py"""
import json
import sys
import time
import urllib.request
import urllib.error
import uuid
from datetime import date, datetime, timedelta

BASE = 'http://localhost:8000'

passed = []
failed = []

def check(name, ok, detail=''):
    (passed if ok else failed).append(name)
    print(f"{'PASS' if ok else 'FAIL'} {name}" + (f" — {detail}" if detail and not ok else ''))

def req(method, path, body=None, token=None, ws=None):
    from urllib.parse import quote
    url = BASE + quote(path, safe='/:?=&%')
    data = json.dumps(body).encode() if body is not None else None
    r = urllib.request.Request(url, data=data, method=method)
    r.add_header('Content-Type', 'application/json')
    if token:
        r.add_header('Authorization', f'Bearer {token}')
    if ws:
        r.add_header('X-Workspace-Id', str(ws))
    try:
        with urllib.request.urlopen(r) as resp:
            raw = resp.read().decode()
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode()
        try:
            return e.code, json.loads(raw)
        except Exception:
            return e.code, {}

def signup(email):
    st, res = req('POST', '/api/v1/auth/register', {
        'email': email, 'password': 'Test1234!', 'display_name': 'E2E테스터',
        'workspace_type': 'PERSONAL', 'workspace_name': 'E2E기본개인',
    })
    if st != 201:
        return None, res
    st2, login = req('POST', '/api/v1/auth/login', {'email': email, 'password': 'Test1234!'})
    return login.get('access_token'), {**res, 'login_status': st2}

def make_personal_ws(token, name):
    st, res = req('POST', '/api/v1/workspaces', {'name': name, 'type': 'PERSONAL'}, token)
    return res.get('id')

tag = uuid.uuid4().hex[:8]
email = f'e2e5e-{int(time.time()*1000) % 10**9}@t.com'

t, res = signup(email)
check('1 회원가입+로그인', bool(t), str(res)[:120])

ws1 = make_personal_ws(t, 'E2E개인1')
check('2 개인 워크스페이스 생성', bool(ws1))
t1 = t

# ── 일정 ──
today = date.today()
start = datetime(today.year, today.month, today.day, 14, 0)
end = datetime(today.year, today.month, today.day, 15, 0)
st, sch = req('POST', '/api/v1/schedules', {
    'title': 'E2E 일정', 'start_at': start.isoformat(),
    'end_at': end.isoformat(), 'all_day': False,
}, t1, ws1)
check('3 일정 등록', st in (200, 201) and sch.get('id'), f'{st} {str(sch)[:150]}')
sch_id = sch.get('id')

# 종일 일정
st, allday = req('POST', '/api/v1/schedules', {
    'title': 'E2E 종일', 'start_at': datetime(today.year, today.month, today.day, 0, 0).isoformat(),
    'all_day': True,
}, t1, ws1)
check('4 종일 일정 등록', st in (200, 201), str(st))

# 여러 날 걸친 일정 (월 경계 포함 확인용)
multi_start = datetime(today.year, today.month, today.day, 22, 0)
multi_end = multi_start + timedelta(days=2, hours=2)
st, multi = req('POST', '/api/v1/schedules', {
    'title': 'E2E 여러날', 'start_at': multi_start.isoformat(),
    'end_at': multi_end.isoformat(),
}, t1, ws1)
check('5 여러 날 일정 등록', st in (200, 201), str(st))

# 기간 겹침 조회: 오늘 하루만 조회해도 여러날 일정이 포함되는지
from_q = datetime(today.year, today.month, today.day, 0, 0).isoformat()
to_q = datetime(today.year, today.month, today.day, 23, 59).isoformat()
st, lst = req('GET', f'/api/v1/schedules?from={from_q}&to={to_q}&size=200', None, t1, ws1)
titles = [s['title'] for s in lst.get('items', [])]
check('6 기간 겹침 조회(여러날 포함)', 'E2E 여러날' in titles and 'E2E 일정' in titles, str(titles))

# 일정 수정
st, upd = req('PATCH', f'/api/v1/schedules/{sch_id}', {'title': 'E2E 일정 수정'}, t1, ws1)
check('7 일정 수정', st == 200 and upd.get('title') == 'E2E 일정 수정', str(st))

# 종료<시작 차단은 프론트 검증(백엔드 미검증 시나리오로 기록)
st, bad = req('POST', '/api/v1/schedules', {
    'title': 'E2E 역전', 'start_at': end.isoformat(), 'end_at': start.isoformat(),
}, t1, ws1)
backend_blocks = st == 400 or st == 422
print(f'INFO 백엔드 시간 역전 검증 여부: {"차단" if backend_blocks else "미차단(프론트 검증 필요)"} status={st}')

# 일정 삭제
st, _ = req('DELETE', f'/api/v1/schedules/{sch_id}', None, t1, ws1)
check('8 일정 삭제', st == 204, str(st))

# ── 할 일 ──
st, todo = req('POST', '/api/v1/todos', {
    'title': 'E2E 할일', 'due_date': today.isoformat(), 'priority': 'high',
}, t1, ws1)
check('9 할 일 등록', st in (200, 201) and todo.get('status') == 'pending', f'{st} {str(todo)[:150]}')
todo_id = todo.get('id')

st, comp = req('POST', f'/api/v1/todos/{todo_id}/complete', {}, t1, ws1)
check('10 할 일 완료+완료시간', st == 200 and comp.get('status') == 'done' and comp.get('completed_at'), f'{st} {str(comp)[:150]}')

st, reo = req('POST', f'/api/v1/todos/{todo_id}/reopen', {}, t1, ws1)
check('11 할 일 재개(완료시간 초기화)', st == 200 and reo.get('status') == 'pending' and not reo.get('completed_at'), f'{st} {str(reo)[:150]}')

st, lst2 = req('GET', '/api/v1/todos?status=pending', None, t1, ws1)
check('12 미완료 필터', any(x['id'] == todo_id for x in lst2.get('items', [])), str(st))

st, _ = req('DELETE', f'/api/v1/todos/{todo_id}', None, t1, ws1)
check('13 할 일 삭제', st == 204, str(st))

# ── 문서함 ──
st, doc = req('POST', '/api/v1/documents', {
    'title': 'E2E 문서', 'doc_category': '보험', 'tags': ['한글태그', '보험'],
}, t1, ws1)
check('14 문서 등록(한글 태그)', st in (200, 201) and doc.get('id'), f'{st} {str(doc)[:150]}')
doc_id = doc.get('id')
check('15 파일 미연결(file_id null)', doc.get('file_id') is None)

st, lst3 = req('GET', '/api/v1/documents?tag=한글태그', None, t1, ws1)
check('16 한글 태그 검색', any(d['id'] == doc_id for d in lst3.get('items', [])), f'{st} total={lst3.get("total")}')

st, upd2 = req('PATCH', f'/api/v1/documents/{doc_id}', {'description': '수정된 설명'}, t1, ws1)
check('17 문서 수정', st == 200 and upd2.get('description') == '수정된 설명', str(st))

# ── 격리: 다른 개인 워크스페이스 ──
ws2 = make_personal_ws(t, 'E2E개인2')
t2 = t
st, iso = req('GET', f'/api/v1/documents/{doc_id}', None, t2, ws2)
check('18 타 워크스페이스 문서 조회 차단', st in (403, 404), str(st))
st, iso2 = req('GET', f'/api/v1/schedules/{multi.get("id")}', None, t2, ws2)
check('19 타 워크스페이스 일정 조회 차단', st in (403, 404), str(st))

# COMPANY 워크스페이스에서 B2C 차단
st, comp_ws = req('POST', '/api/v1/workspaces', {'name': 'E2E회사', 'type': 'COMPANY'}, t)
tc = t
st, blocked = req('GET', '/api/v1/schedules', None, tc, comp_ws.get("id"))
check('20 COMPANY에서 일정 API 차단', st == 403, str(st))

# 문서 삭제(원래 워크스페이스)
st, _ = req('DELETE', f'/api/v1/documents/{doc_id}', None, t1, ws1)
check('21 문서 삭제', st == 204, str(st))

print(f'\n결과: {len(passed)} PASS / {len(failed)} FAIL')
if failed:
    print('실패:', failed)
    sys.exit(1)
