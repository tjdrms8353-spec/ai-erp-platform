"""B2C 개인 관리 API 테스트 (3단계-4).

검증: 계좌 잔액 연동 정합성(수정·삭제·계좌이동·유형변경 복구), 멱등키,
분류 시드/보호, 집계, 일정·할일·문서 CRUD, 워크스페이스 격리, 동시 세션.
"""
from datetime import datetime
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from app.db.models.b2c import PersonalAccount
from app.db.session import _enable_sqlite_fk, get_db
from app.main import app


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client, email, ws_type="PERSONAL", **kw):
    client.post("/api/v1/auth/register",
                json={"email": email, "password": "password123", "display_name": "user",
                      "workspace_type": ws_type, **kw})


def _auth(client, email):
    return client.post("/api/v1/auth/login",
                       json={"email": email, "password": "password123"}).json()["access_token"]


def _ws(client, token):
    return client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()["workspaces"][0]["id"]


def _h(token, ws_id, extra=None):
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(ws_id), **(extra or {})}


@pytest.fixture()
def personal(client):
    """PERSONAL 워크스페이스 + 계좌(잔액 0) + 분류 시드."""
    _register(client, "me@example.com")
    token = _auth(client, "me@example.com")
    ws = _ws(client, token)
    h = _h(token, ws)
    acc = client.post("/api/v1/accounts", headers=h,
                      json={"name": "내 통장", "type": "bank", "initial_balance": "0"}).json()
    # 분류 시드 트리거
    cats = client.get("/api/v1/categories", headers=h).json()
    return {"token": token, "ws": ws, "h": h, "acc": acc["id"], "cats": cats}


def _txn(client, h, acc, type_, amount, date="2026-12-01", category_id=None, headers=None):
    return client.post("/api/v1/transactions", headers=headers or h, json={
        "account_id": acc, "txn_date": date, "type": type_, "amount": amount,
        **({"category_id": category_id} if category_id else {}),
    })


def _balance(client, h, acc):
    return Decimal(client.get(f"/api/v1/accounts/{acc}", headers=h).json()["balance"])


def _cat(cats, name, type_):
    return next(c["id"] for c in cats if c["name"] == name and c["type"] == type_)


# ── 계좌 ──────────────────────────────────────────────

def test_account_crud_and_summary(client, personal):
    h = personal["h"]
    # 유형별 계좌
    client.post("/api/v1/accounts", headers=h, json={"name": "지갑", "type": "cash", "initial_balance": "50000"})
    client.post("/api/v1/accounts", headers=h, json={"name": "카드", "type": "card"})
    accs = client.get("/api/v1/accounts", headers=h).json()
    assert len(accs) == 3
    # 비활성화
    acc_id = client.post("/api/v1/accounts", headers=h,
                         json={"name": "구계좌", "type": "bank"}).json()["id"]
    client.patch(f"/api/v1/accounts/{acc_id}", headers=h, json={"is_active": False})
    active = client.get("/api/v1/accounts", headers=h).json()
    all_incl = client.get("/api/v1/accounts", headers=h, params={"include_inactive": True}).json()
    assert len(active) == 3 and len(all_incl) == 4
    # 잔액 집계 — cash+bank만 자산 합산, card 별도
    summary = client.get("/api/v1/accounts/balance-summary", headers=h).json()
    assert Decimal(summary["by_type"]["cash"]) == Decimal("50000")
    assert Decimal(summary["asset_total"]) == Decimal("50000")  # card 미포함


def test_negative_balance_allowed(client, personal):
    """개인 계좌는 음수 잔액 허용 — 지출 초과도 기록 가능."""
    h, acc = personal["h"], personal["acc"]
    assert _txn(client, h, acc, "expense", "10000").status_code == 201
    assert _balance(client, h, acc) == Decimal("-10000")


def test_inactive_account_blocked(client, personal):
    h = personal["h"]
    acc = client.post("/api/v1/accounts", headers=h, json={"name": "폐쇄", "type": "bank"}).json()["id"]
    client.patch(f"/api/v1/accounts/{acc}", headers=h, json={"is_active": False})
    resp = _txn(client, h, acc, "income", "100")
    assert resp.status_code == 422 and resp.json()["code"] == "INACTIVE_ACCOUNT"


# ── 거래 + 잔액 정합성 ────────────────────────────────

def test_transaction_flow_balance(client, personal):
    """통합: 수입2,000,000 → 식비100,000 → 교통50,000 → 수정80,000 → 교통취소."""
    h, acc, cats = personal["h"], personal["acc"], personal["cats"]
    salary = _cat(cats, "급여", "income")
    food = _cat(cats, "식비", "expense")
    transit = _cat(cats, "교통비", "expense")

    assert _txn(client, h, acc, "income", "2000000", category_id=salary).status_code == 201
    t_food = _txn(client, h, acc, "expense", "100000", category_id=food).json()
    t_transit = _txn(client, h, acc, "expense", "50000", category_id=transit).json()
    assert _balance(client, h, acc) == Decimal("1850000")

    # 식비 100,000 → 80,000 수정 → +20,000 복구
    resp = client.patch(f"/api/v1/transactions/{t_food['id']}", headers=h, json={"amount": "80000"})
    assert resp.status_code == 200
    assert _balance(client, h, acc) == Decimal("1870000")

    # 교통비 취소 → +50,000 복구
    assert client.delete(f"/api/v1/transactions/{t_transit['id']}", headers=h).status_code == 204
    assert _balance(client, h, acc) == Decimal("1920000")
    # 취소 거래는 목록에서 제외
    items = client.get("/api/v1/transactions", headers=h).json()["items"]
    assert len(items) == 2


def test_txn_update_account_and_type_change(client, personal):
    h = personal["h"]
    acc2 = client.post("/api/v1/accounts", headers=h, json={"name": "통장2", "type": "bank"}).json()["id"]
    t = _txn(client, h, personal["acc"], "income", "100000").json()

    # 계좌 변경 — 기존 계좌 -100,000, 신규 +100,000
    client.patch(f"/api/v1/transactions/{t['id']}", headers=h, json={"account_id": acc2})
    assert _balance(client, h, personal["acc"]) == Decimal("0")
    assert _balance(client, h, acc2) == Decimal("100000")

    # 유형 변경 income→expense — 효과 상쇄 후 반대 적용: 100,000 → -100,000
    client.patch(f"/api/v1/transactions/{t['id']}", headers=h, json={"type": "expense"})
    assert _balance(client, h, acc2) == Decimal("-100000")


def test_txn_validation(client, personal):
    h, acc, cats = personal["h"], personal["acc"], personal["cats"]
    # 0원 차단(스키마 gt=0)
    assert _txn(client, h, acc, "income", "0").status_code == 422
    # 없는 계좌
    assert _txn(client, h, 99999, "income", "100").status_code == 404
    # 없는 분류
    assert _txn(client, h, acc, "income", "100", category_id=99999).status_code == 404
    # 분류 유형 불일치 — 지출 분류에 수입 거래
    food = _cat(cats, "식비", "expense")
    resp = _txn(client, h, acc, "income", "100", category_id=food)
    assert resp.status_code == 422 and resp.json()["code"] == "CATEGORY_TYPE_MISMATCH"


def test_txn_idempotency(client, personal):
    h, acc = personal["h"], personal["acc"]
    kh = _h(personal["token"], personal["ws"], {"Idempotency-Key": "txn-1"})
    t1 = _txn(client, h, acc, "income", "10000", headers=kh)
    t2 = _txn(client, h, acc, "income", "10000", headers=kh)
    assert t1.status_code == 201 and t2.json()["id"] == t1.json()["id"]
    assert _balance(client, h, acc) == Decimal("10000")  # 중복 반영 없음
    # 동일 키 + 다른 내용 → 409
    resp = _txn(client, h, acc, "income", "5000", headers=kh)
    assert resp.status_code == 409 and resp.json()["code"] == "IDEMPOTENCY_CONFLICT"


def test_txn_filters(client, personal):
    h, acc, cats = personal["h"], personal["acc"], personal["cats"]
    _txn(client, h, acc, "income", "1000", date="2026-11-01")
    _txn(client, h, acc, "expense", "500", date="2026-12-05")
    all_ = client.get("/api/v1/transactions", headers=h).json()
    assert all_["total"] == 2
    dec = client.get("/api/v1/transactions", headers=h,
                     params={"from": "2026-12-01", "to": "2026-12-31"}).json()
    assert dec["total"] == 1
    inc = client.get("/api/v1/transactions", headers=h, params={"type": "income"}).json()
    assert inc["total"] == 1
    acc_items = client.get(f"/api/v1/accounts/{acc}/transactions", headers=h).json()
    assert acc_items["total"] == 2


def test_concurrent_sessions_balance(client, personal, db_session):
    """독립 세션에서 잔액 갱신 — stale ORM 상태여도 원자 델타로 유실 없음."""
    from app.db.models.core import Membership, User
    from app.schemas.b2c import TransactionCreate
    from app.services.b2c import transactions as svc

    h, acc = personal["h"], personal["acc"]
    # 세션1의 열린 트랜잭션 해제 — SQLite 파일 잠금 해제 후 세션2 쓰기 가능
    db_session.rollback()
    # 세션2로 거래 1건 처리(+1000) — 세션1이 캐시한 잔액과 무관하게 DB 원자 반영
    engine = db_session.get_bind()
    S2 = sessionmaker(bind=engine, autocommit=False, autoflush=False)
    db2 = S2()
    user = db2.scalar(db_session.query(User).filter_by(email="me@example.com").statement)
    svc.create_transaction(db2, personal["ws"], user,
                           TransactionCreate(account_id=acc, txn_date="2026-12-01",
                                             type="income", amount="1000"))
    # API(세션1)로 -300
    _txn(client, h, acc, "expense", "300")
    assert _balance(client, h, acc) == Decimal("700")
    db2.close()


# ── 분류 ──────────────────────────────────────────────

def test_categories_seed_and_custom(client, personal):
    h, cats = personal["h"], personal["cats"]
    # 기본 분류 자동 시드 — 수입 4 + 지출 9, 시스템 표시
    incomes = [c for c in cats if c["type"] == "income"]
    expenses = [c for c in cats if c["type"] == "expense"]
    assert len(incomes) == 4 and len(expenses) == 9
    assert all(c["is_system"] for c in cats)
    # 재조회해도 중복 생성 없음
    cats2 = client.get("/api/v1/categories", headers=h).json()
    assert len(cats2) == len(cats)
    # 사용자 정의 생성 + 중복 이름 차단
    resp = client.post("/api/v1/categories", headers=h, json={"name": "용돈2", "type": "income"})
    assert resp.status_code == 201 and resp.json()["is_system"] is False
    resp = client.post("/api/v1/categories", headers=h, json={"name": "용돈2", "type": "income"})
    assert resp.status_code == 409
    # 시스템 분류 수정 차단
    sys_id = cats[0]["id"]
    resp = client.patch(f"/api/v1/categories/{sys_id}", headers=h, json={"name": "x"})
    assert resp.status_code == 422 and resp.json()["code"] == "SYSTEM_CATEGORY"


# ── 집계 ──────────────────────────────────────────────

def test_analytics(client, personal):
    h, acc, cats = personal["h"], personal["acc"], personal["cats"]
    food = _cat(cats, "식비", "expense")
    transit = _cat(cats, "교통비", "expense")
    salary = _cat(cats, "급여", "income")

    _txn(client, h, acc, "income", "2000000", date="2026-11-10", category_id=salary)
    _txn(client, h, acc, "expense", "100000", date="2026-12-01", category_id=food)
    t = _txn(client, h, acc, "expense", "50000", date="2026-12-02", category_id=transit).json()
    _txn(client, h, acc, "expense", "30000", date="2026-12-03")  # 미분류

    s = client.get("/api/v1/analytics/summary", headers=h).json()
    assert Decimal(s["income_total"]) == Decimal("2000000")
    assert Decimal(s["expense_total"]) == Decimal("180000")
    assert Decimal(s["net_income"]) == Decimal("1820000")

    by_cat = client.get("/api/v1/analytics/by-category", headers=h).json()
    totals = {c["category_name"]: Decimal(c["total"]) for c in by_cat}
    assert totals["식비"] == Decimal("100000") and totals["교통비"] == Decimal("50000")
    assert "미분류" in totals
    assert abs(sum(c["ratio"] for c in by_cat) - 1.0) < 0.01

    monthly = client.get("/api/v1/analytics/monthly", headers=h).json()
    dec = next(m for m in monthly if m["month"] == "2026-12")
    assert Decimal(dec["expense"]) == Decimal("180000")

    # 취소 거래는 집계 제외
    client.delete(f"/api/v1/transactions/{t['id']}", headers=h)
    s2 = client.get("/api/v1/analytics/summary", headers=h).json()
    assert Decimal(s2["expense_total"]) == Decimal("130000")


def test_analytics_empty(client, personal):
    s = client.get("/api/v1/analytics/summary", headers=personal["h"]).json()
    assert Decimal(s["income_total"]) == 0 and Decimal(s["expense_total"]) == 0
    assert client.get("/api/v1/analytics/by-category", headers=personal["h"]).json() == []


# ── 일정 ──────────────────────────────────────────────

def test_schedule_crud_and_validation(client, personal):
    h = personal["h"]
    # 종료 < 시작 차단
    resp = client.post("/api/v1/schedules", headers=h, json={
        "title": "잘못된 일정", "start_at": "2026-12-10T15:00:00", "end_at": "2026-12-10T14:00:00"})
    assert resp.status_code == 422
    # 정상 생성 + 기간 조회
    s = client.post("/api/v1/schedules", headers=h, json={
        "title": "미팅", "start_at": "2026-12-10T10:00:00", "end_at": "2026-12-10T11:00:00"}).json()
    s2 = client.post("/api/v1/schedules", headers=h, json={
        "title": "종일", "start_at": "2026-12-15T00:00:00", "all_day": True}).json()
    assert s2["all_day"] is True
    # 12월 범위 → 2건
    items = client.get("/api/v1/schedules", headers=h,
                       params={"from": "2026-12-01T00:00:00", "to": "2026-12-31T23:59:59"}).json()
    assert items["total"] == 2
    # 11월 범위 → 0건
    assert client.get("/api/v1/schedules", headers=h,
                      params={"from": "2026-11-01T00:00:00", "to": "2026-11-30T23:59:59"}).json()["total"] == 0
    # 수정/삭제
    client.patch(f"/api/v1/schedules/{s['id']}", headers=h, json={"title": "변경된 미팅"})
    assert client.delete(f"/api/v1/schedules/{s['id']}", headers=h).status_code == 204
    assert client.get(f"/api/v1/schedules/{s['id']}", headers=h).status_code == 404


# ── 할 일 ─────────────────────────────────────────────

def test_todo_crud_and_complete(client, personal):
    h = personal["h"]
    t = client.post("/api/v1/todos", headers=h, json={
        "title": "보고서", "due_date": "2026-12-20", "priority": "high"}).json()
    assert t["status"] == "pending" and t["priority"] == "high"
    # 잘못된 우선순위
    assert client.post("/api/v1/todos", headers=h,
                       json={"title": "x", "priority": "urgent"}).status_code == 422
    # 완료 → completed_at 기록, 완료 취소 → pending 복귀
    done = client.post(f"/api/v1/todos/{t['id']}/complete", headers=h).json()
    assert done["status"] == "done" and done["completed_at"]
    reopened = client.post(f"/api/v1/todos/{t['id']}/reopen", headers=h).json()
    assert reopened["status"] == "pending" and reopened["completed_at"] is None
    # 미완료 필터 + 마감일 필터
    pending = client.get("/api/v1/todos", headers=h, params={"status": "pending"}).json()
    assert pending["total"] == 1
    assert client.get("/api/v1/todos", headers=h,
                      params={"due_to": "2026-12-01"}).json()["total"] == 0


# ── 문서함 ────────────────────────────────────────────

def test_personal_documents(client, personal):
    h = personal["h"]
    d = client.post("/api/v1/documents", headers=h, json={
        "title": "보험증권", "doc_category": "보험", "doc_date": "2026-11-01",
        "tags": ["보험", "자동차"], "expires_at": "2027-11-01"}).json()
    assert d["tags"] == ["보험", "자동차"] and d["file_id"] is None
    # 필터: 유형·태그
    assert client.get("/api/v1/documents", headers=h, params={"doc_category": "보험"}).json()["total"] == 1
    assert client.get("/api/v1/documents", headers=h, params={"tag": "자동차"}).json()["total"] == 1
    assert client.get("/api/v1/documents", headers=h, params={"tag": "없는태그"}).json()["total"] == 0
    # 수정 + 삭제
    client.patch(f"/api/v1/documents/{d['id']}", headers=h, json={"title": "자동차보험증권"})
    assert client.get(f"/api/v1/documents/{d['id']}", headers=h).json()["title"] == "자동차보험증권"
    assert client.delete(f"/api/v1/documents/{d['id']}", headers=h).status_code == 204


# ── 보안/격리 ─────────────────────────────────────────

def test_b2c_security(client, personal):
    h, acc = personal["h"], personal["acc"]
    # 비인증 차단
    assert client.get("/api/v1/accounts").status_code in (401, 422)
    # 다른 PERSONAL 워크스페이스 데이터 접근 차단 — 멤버 아니면 404
    _register(client, "other@example.com")
    ot = _auth(client, "other@example.com")
    assert client.get("/api/v1/accounts", headers=_h(ot, personal["ws"])).status_code == 404
    # 같은 사용자의 두 번째 PERSONAL WS에서도 데이터 격리
    ws2 = client.post("/api/v1/workspaces", headers={"Authorization": f"Bearer {personal['token']}"},
                      json={"name": "개인2", "type": "PERSONAL"}).json()["id"]
    assert client.get(f"/api/v1/accounts/{acc}", headers=_h(personal["token"], ws2)).status_code == 404
    # COMPANY 워크스페이스 B2C 차단
    _register(client, "biz@example.com", ws_type="COMPANY")
    bt = _auth(client, "biz@example.com")
    bws = _ws(client, bt)
    assert client.get("/api/v1/accounts", headers=_h(bt, bws)).status_code == 403
    assert client.get("/api/v1/transactions", headers=_h(bt, bws)).status_code == 403
    # SOLE_PROPRIETOR도 차단
    _register(client, "solo@example.com", ws_type="SOLE_PROPRIETOR")
    st = _auth(client, "solo@example.com")
    sws = _ws(client, st)
    assert client.get("/api/v1/todos", headers=_h(st, sws)).status_code == 403
    # viewer 쓰기 차단
    _register(client, "v2@example.com")
    inv = client.post(f"/api/v1/workspaces/{personal['ws']}/invites",
                      headers={"Authorization": f"Bearer {personal['token']}"},
                      json={"email": "v2@example.com", "role": "viewer"}).json()
    vt = _auth(client, "v2@example.com")
    client.post(f"/api/v1/invites/{inv['token']}/accept", headers={"Authorization": f"Bearer {vt}"})
    assert client.get("/api/v1/accounts", headers=_h(vt, personal["ws"])).status_code == 200
    assert client.post("/api/v1/accounts", headers=_h(vt, personal["ws"]),
                       json={"name": "x", "type": "bank"}).status_code == 403
    # 교차 WS 참조 — 다른 WS 계좌로 거래 등록
    _register(client, "other2@example.com")
    o2t = _auth(client, "other2@example.com")
    o2ws = _ws(client, o2t)
    o2acc = client.post("/api/v1/accounts", headers=_h(o2t, o2ws),
                        json={"name": "남의계좌", "type": "bank"}).json()["id"]
    resp = _txn(client, h, o2acc, "income", "100")
    assert resp.status_code == 404
