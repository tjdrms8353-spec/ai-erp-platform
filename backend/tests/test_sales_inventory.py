"""매출/수금/재고 API 테스트 (3단계-2).

검증: 상태 전이·금액 서버 계산·미수금·초과수금·멱등키·음수재고·
부분출고 롤백·정합성·워크스페이스 격리·권한.
"""
import threading
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.db.models.b2b import Inventory, InventoryMovement, Sale
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client, email, **kw):
    client.post("/api/v1/auth/register",
                json={"email": email, "password": "password123", "display_name": "user", **kw})


def _auth(client, email):
    return client.post("/api/v1/auth/login",
                       json={"email": email, "password": "password123"}).json()["access_token"]


def _h(token, ws_id, extra=None):
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(ws_id), **(extra or {})}


@pytest.fixture()
def biz(client):
    """COMPANY 워크스페이스 + owner 토큰 + 거래처 + 상품(재고 100)."""
    _register(client, "owner@example.com")
    token = _auth(client, "owner@example.com")
    ws_id = client.post("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"},
                        json={"name": "테스트사", "type": "COMPANY"}).json()["id"]
    h = _h(token, ws_id)
    cust = client.post("/api/v1/customers", headers=h, json={"name": "거래처A"}).json()
    prod = client.post("/api/v1/products", headers=h,
                       json={"sku": "P-1", "name": "상품1", "price": "1000"}).json()
    prod2 = client.post("/api/v1/products", headers=h,
                        json={"sku": "P-2", "name": "상품2", "price": "2000"}).json()
    # 초기 재고 100 확보
    client.post("/api/v1/inventory/adjustments", headers=h,
                json={"product_id": prod["id"], "qty": "100", "reason": "초기 재고"})
    return {"token": token, "ws": ws_id, "h": h,
            "cust": cust["id"], "prod": prod["id"], "prod2": prod2["id"]}


def _make_sale(client, h, cust, items=None):
    body = {"customer_id": cust, "items": items or
            [{"product_id": None, "description": "용역", "qty": "1", "unit_price": "100000"}]}
    resp = client.post("/api/v1/sales", headers=h, json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


# ── 매출 생성/조회 ──────────────────────────────────────

def test_sale_create_amounts_server_side(client, biz):
    """공급가/부가세(10%)/합계는 서버 계산 — 품목 합계 기준."""
    s = _make_sale(client, biz["h"], biz["cust"], items=[
        {"product_id": biz["prod"], "qty": "10", "unit_price": "1000"},
        {"description": "운송비", "qty": "1", "unit_price": "5000"},
    ])
    assert s["status"] == "quote"
    assert Decimal(s["supply_amount"]) == Decimal("15000")  # 10*1000 + 5000
    assert Decimal(s["tax_amount"]) == Decimal("1500")
    assert Decimal(s["total_amount"]) == Decimal("16500")
    assert Decimal(s["receivable_amount"]) == Decimal("16500")
    assert s["doc_no"].startswith("S-")
    assert len(s["items"]) == 2
    # product 연결 품목은 상품명이 자동 보완
    assert s["items"][0]["description"] == "상품1"


def test_sale_doc_no_auto_and_custom(client, biz):
    s1 = _make_sale(client, biz["h"], biz["cust"])
    s2 = _make_sale(client, biz["h"], biz["cust"])
    assert s1["doc_no"] != s2["doc_no"]
    # 사용자 지정 doc_no 중복 → 409
    body = {"customer_id": biz["cust"], "doc_no": "CUSTOM-1",
            "items": [{"description": "x", "qty": "1", "unit_price": "1"}]}
    assert client.post("/api/v1/sales", headers=biz["h"], json=body).status_code == 201
    resp = client.post("/api/v1/sales", headers=biz["h"], json=body)
    assert resp.status_code == 409 and resp.json()["code"] == "DUPLICATE"


def test_sale_wrong_refs_blocked(client, biz):
    """다른 WS의 거래처/상품 참조 차단."""
    ws2 = client.post("/api/v1/workspaces", headers={"Authorization": f"Bearer {biz['token']}"},
                      json={"name": "다른사", "type": "COMPANY"}).json()["id"]
    h2 = _h(biz["token"], ws2)
    cust2 = client.post("/api/v1/customers", headers=h2, json={"name": "다른거래처"}).json()
    # 다른 WS 거래처
    resp = client.post("/api/v1/sales", headers=biz["h"],
                       json={"customer_id": cust2["id"], "items": [{"description": "x", "qty": "1", "unit_price": "1"}]})
    assert resp.status_code == 404
    # 다른 WS 상품
    prod2 = client.post("/api/v1/products", headers=h2, json={"sku": "X", "name": "x"}).json()
    resp = client.post("/api/v1/sales", headers=biz["h"],
                       json={"customer_id": biz["cust"],
                             "items": [{"product_id": prod2["id"], "qty": "1", "unit_price": "1"}]})
    assert resp.status_code == 404


def test_sale_list_filters(client, biz):
    _make_sale(client, biz["h"], biz["cust"])
    _make_sale(client, biz["h"], biz["cust"])
    resp = client.get("/api/v1/sales", headers=biz["h"]).json()
    assert resp["total"] == 2
    resp = client.get("/api/v1/sales", headers=biz["h"],
                      params={"status": "quote", "customer_id": biz["cust"]}).json()
    assert resp["total"] == 2
    resp = client.get("/api/v1/sales", headers=biz["h"], params={"status": "paid"}).json()
    assert resp["total"] == 0


# ── 상태 전이 ───────────────────────────────────────────

def test_issue_and_edit_rules(client, biz):
    s = _make_sale(client, biz["h"], biz["cust"])
    # quote 수정 가능
    resp = client.patch(f"/api/v1/sales/{s['id']}", headers=biz["h"], json={"memo": "수정"})
    assert resp.status_code == 200
    # 확정
    resp = client.post(f"/api/v1/sales/{s['id']}/issue", headers=biz["h"])
    assert resp.status_code == 200 and resp.json()["status"] == "issued"
    # 중복 확정 차단
    resp = client.post(f"/api/v1/sales/{s['id']}/issue", headers=biz["h"])
    assert resp.status_code == 422 and resp.json()["code"] == "INVALID_STATE"
    # 확정 후 수정 차단
    resp = client.patch(f"/api/v1/sales/{s['id']}", headers=biz["h"], json={"memo": "x"})
    assert resp.status_code == 422


def test_cancel_rules(client, biz):
    # quote 상태 취소 가능
    s = _make_sale(client, biz["h"], biz["cust"])
    assert client.post(f"/api/v1/sales/{s['id']}/cancel", headers=biz["h"]).json()["status"] == "cancelled"
    # 취소된 매출 수금 차단
    resp = client.post(f"/api/v1/sales/{s['id']}/payments", headers=biz["h"],
                       json={"paid_date": "2026-11-30", "amount": "100"})
    assert resp.status_code == 422
    # issued 상태 취소 가능(수금/출고 없을 때)
    s2 = _make_sale(client, biz["h"], biz["cust"])
    client.post(f"/api/v1/sales/{s2['id']}/issue", headers=biz["h"])
    assert client.post(f"/api/v1/sales/{s2['id']}/cancel", headers=biz["h"]).status_code == 200


def test_history_recorded(client, biz):
    s = _make_sale(client, biz["h"], biz["cust"])
    client.post(f"/api/v1/sales/{s['id']}/issue", headers=biz["h"])
    hist = client.get(f"/api/v1/sales/{s['id']}/history", headers=biz["h"]).json()
    actions = [h["action"] for h in hist]
    assert "sale.create" in actions and "sale.issue" in actions


# ── 수금 ────────────────────────────────────────────────

def test_payment_partial_and_full(client, biz):
    s = _make_sale(client, biz["h"], biz["cust"], items=[
        {"description": "x", "qty": "1", "unit_price": "10000"}])
    client.post(f"/api/v1/sales/{s['id']}/issue", headers=biz["h"])
    total = Decimal(s["total_amount"])  # 11000

    # 1차 부분 수금
    resp = client.post(f"/api/v1/sales/{s['id']}/payments", headers=biz["h"],
                       json={"paid_date": "2026-11-30", "amount": "5000", "method": "bank"})
    assert resp.status_code == 201, resp.text
    sale = client.get(f"/api/v1/sales/{s['id']}", headers=biz["h"]).json()
    assert sale["status"] == "partially_paid"
    assert Decimal(sale["paid_amount"]) == Decimal("5000")
    assert Decimal(sale["receivable_amount"]) == total - Decimal("5000")

    # 2차 잔액 수금 → paid
    resp = client.post(f"/api/v1/sales/{s['id']}/payments", headers=biz["h"],
                       json={"paid_date": "2026-11-30", "amount": str(total - Decimal("5000"))})
    assert resp.status_code == 201
    sale = client.get(f"/api/v1/sales/{s['id']}", headers=biz["h"]).json()
    assert sale["status"] == "paid" and Decimal(sale["receivable_amount"]) == 0

    # 수금 내역 조회
    pays = client.get(f"/api/v1/sales/{s['id']}/payments", headers=biz["h"]).json()
    assert len(pays) == 2


def test_payment_exceeded_and_invalid(client, biz):
    s = _make_sale(client, biz["h"], biz["cust"], items=[
        {"description": "x", "qty": "1", "unit_price": "10000"}])
    # quote 상태 수금 차단
    resp = client.post(f"/api/v1/sales/{s['id']}/payments", headers=biz["h"],
                       json={"paid_date": "2026-11-30", "amount": "100"})
    assert resp.status_code == 422

    client.post(f"/api/v1/sales/{s['id']}/issue", headers=biz["h"])
    # 초과 수금 차단 (total 11000)
    resp = client.post(f"/api/v1/sales/{s['id']}/payments", headers=biz["h"],
                       json={"paid_date": "2026-11-30", "amount": "12000"})
    assert resp.status_code == 400 and resp.json()["code"] == "RECEIVABLE_EXCEEDED"
    # 0원 수금 차단 (스키마 gt=0 → 422)
    resp = client.post(f"/api/v1/sales/{s['id']}/payments", headers=biz["h"],
                       json={"paid_date": "2026-11-30", "amount": "0"})
    assert resp.status_code == 422


def test_payment_idempotency(client, biz):
    s = _make_sale(client, biz["h"], biz["cust"], items=[
        {"description": "x", "qty": "1", "unit_price": "10000"}])
    client.post(f"/api/v1/sales/{s['id']}/issue", headers=biz["h"])
    body = {"paid_date": "2026-11-30", "amount": "5000"}
    key = {"Idempotency-Key": "pay-1"}

    p1 = client.post(f"/api/v1/sales/{s['id']}/payments", headers=_h(biz["token"], biz["ws"], key), json=body)
    assert p1.status_code == 201
    # 동일 키+동일 내용 → 같은 결과 재반환(중복 수금 안 됨)
    p2 = client.post(f"/api/v1/sales/{s['id']}/payments", headers=_h(biz["token"], biz["ws"], key), json=body)
    assert p2.status_code in (200, 201) and p2.json()["id"] == p1.json()["id"]
    pays = client.get(f"/api/v1/sales/{s['id']}/payments", headers=biz["h"]).json()
    assert len(pays) == 1
    # 동일 키+다른 내용 → 409 충돌
    resp = client.post(f"/api/v1/sales/{s['id']}/payments", headers=_h(biz["token"], biz["ws"], key),
                       json={"paid_date": "2026-11-30", "amount": "3000"})
    assert resp.status_code == 409 and resp.json()["code"] == "IDEMPOTENCY_CONFLICT"


def test_cancel_blocked_with_payments(client, biz):
    s = _make_sale(client, biz["h"], biz["cust"])
    client.post(f"/api/v1/sales/{s['id']}/issue", headers=biz["h"])
    client.post(f"/api/v1/sales/{s['id']}/payments", headers=biz["h"],
                json={"paid_date": "2026-11-30", "amount": "100"})
    resp = client.post(f"/api/v1/sales/{s['id']}/cancel", headers=biz["h"])
    assert resp.status_code == 409 and resp.json()["code"] == "SALE_HAS_PAYMENTS"


def test_receivables_list_and_summary(client, biz):
    s = _make_sale(client, biz["h"], biz["cust"], items=[
        {"description": "x", "qty": "1", "unit_price": "10000"}])
    client.post(f"/api/v1/sales/{s['id']}/issue", headers=biz["h"])
    rec = client.get("/api/v1/sales/receivables", headers=biz["h"]).json()
    assert rec["total"] == 1 and rec["items"][0]["sale_id"] == s["id"]
    summary = client.get("/api/v1/sales/receivables/by-customer", headers=biz["h"]).json()
    assert summary[0]["customer_id"] == biz["cust"]
    assert Decimal(summary[0]["total_receivable"]) == Decimal(s["total_amount"])
    # 전액 수금 후 미수금 목록에서 제외
    client.post(f"/api/v1/sales/{s['id']}/payments", headers=biz["h"],
                json={"paid_date": "2026-11-30", "amount": s["total_amount"]})
    assert client.get("/api/v1/sales/receivables", headers=biz["h"]).json()["total"] == 0


# ── 재고 조정 ───────────────────────────────────────────

def test_adjust_increase_decrease(client, biz, db_session):
    h = biz["h"]
    # 증가
    resp = client.post("/api/v1/inventory/adjustments", headers=h,
                       json={"product_id": biz["prod"], "qty": "50", "reason": "입고"})
    assert resp.status_code == 201
    # 감소
    resp = client.post("/api/v1/inventory/adjustments", headers=h,
                       json={"product_id": biz["prod"], "qty": "-20", "reason": "분실"})
    assert resp.status_code == 201
    stock = client.get(f"/api/v1/inventory/{biz['prod']}", headers=h).json()
    assert Decimal(stock[0]["quantity"]) == Decimal("130")  # 100+50-20
    # 이력에 사유 기록
    movs = client.get("/api/v1/inventory/movements", headers=h).json()
    assert any(m["movement_type"] == "adjust" for m in movs["items"])


def test_adjust_negative_stock_blocked(client, biz):
    resp = client.post("/api/v1/inventory/adjustments", headers=biz["h"],
                       json={"product_id": biz["prod"], "qty": "-200", "reason": "초과 감소"})
    assert resp.status_code == 409 and resp.json()["code"] == "INSUFFICIENT_STOCK"
    # 재고 변동 없음
    stock = client.get(f"/api/v1/inventory/{biz['prod']}", headers=biz["h"]).json()
    assert Decimal(stock[0]["quantity"]) == Decimal("100")


def test_adjust_reason_required_and_idem(client, biz):
    # 사유 필수
    resp = client.post("/api/v1/inventory/adjustments", headers=biz["h"],
                       json={"product_id": biz["prod"], "qty": "5"})
    assert resp.status_code == 422
    # 멱등키 동일 내용 → 중복 반영 안 됨
    body = {"product_id": biz["prod"], "qty": "5", "reason": "테스트"}
    key = {"Idempotency-Key": "adj-1"}
    r1 = client.post("/api/v1/inventory/adjustments", headers=_h(biz["token"], biz["ws"], key), json=body)
    r2 = client.post("/api/v1/inventory/adjustments", headers=_h(biz["token"], biz["ws"], key), json=body)
    assert r1.json()["id"] == r2.json()["id"]
    stock = client.get(f"/api/v1/inventory/{biz['prod']}", headers=biz["h"]).json()
    assert Decimal(stock[0]["quantity"]) == Decimal("105")  # 5만 한 번 반영


# ── 출고 ────────────────────────────────────────────────

def test_ship_deducts_stock(client, biz, db_session):
    s = _make_sale(client, biz["h"], biz["cust"], items=[
        {"product_id": biz["prod"], "qty": "10", "unit_price": "1000"}])
    client.post(f"/api/v1/sales/{s['id']}/issue", headers=biz["h"])
    resp = client.post(f"/api/v1/sales/{s['id']}/ship", headers=biz["h"])
    assert resp.status_code == 200 and resp.json()["shipped_at"]
    stock = client.get(f"/api/v1/inventory/{biz['prod']}", headers=biz["h"]).json()
    assert Decimal(stock[0]["quantity"]) == Decimal("90")
    # movements out 기록
    movs = db_session.query(InventoryMovement).filter_by(ref_type="sale", ref_id=s["id"]).all()
    assert len(movs) == 1 and movs[0].movement_type == "out" and movs[0].qty == Decimal("-10")
    # 출고된 매출 취소 차단
    resp = client.post(f"/api/v1/sales/{s['id']}/cancel", headers=biz["h"])
    assert resp.status_code == 409 and resp.json()["code"] == "SALE_SHIPPED"


def test_ship_duplicate_and_quote_blocked(client, biz):
    s = _make_sale(client, biz["h"], biz["cust"], items=[
        {"product_id": biz["prod"], "qty": "5", "unit_price": "1000"}])
    # quote 상태 출고 차단
    resp = client.post(f"/api/v1/sales/{s['id']}/ship", headers=biz["h"])
    assert resp.status_code == 422
    client.post(f"/api/v1/sales/{s['id']}/issue", headers=biz["h"])
    client.post(f"/api/v1/sales/{s['id']}/ship", headers=biz["h"])
    # 중복 출고 차단 — 재고 추가 차감 없음
    resp = client.post(f"/api/v1/sales/{s['id']}/ship", headers=biz["h"])
    assert resp.status_code == 409 and resp.json()["code"] == "ALREADY_SHIPPED"
    stock = client.get(f"/api/v1/inventory/{biz['prod']}", headers=biz["h"]).json()
    assert Decimal(stock[0]["quantity"]) == Decimal("95")


def test_ship_partial_failure_rolls_back(client, biz, db_session):
    """여러 품목 중 일부 재고 부족 → 전체 출고 롤백."""
    s = _make_sale(client, biz["h"], biz["cust"], items=[
        {"product_id": biz["prod"], "qty": "10", "unit_price": "1000"},   # 재고 100 OK
        {"product_id": biz["prod2"], "qty": "5", "unit_price": "2000"},   # 재고 0 → 부족
    ])
    client.post(f"/api/v1/sales/{s['id']}/issue", headers=biz["h"])
    resp = client.post(f"/api/v1/sales/{s['id']}/ship", headers=biz["h"])
    assert resp.status_code == 409 and resp.json()["code"] == "INSUFFICIENT_STOCK"
    # prod1 재고도 차감되지 않음 + shipped_at 미설정
    stock = client.get(f"/api/v1/inventory/{biz['prod']}", headers=biz["h"]).json()
    assert Decimal(stock[0]["quantity"]) == Decimal("100")
    sale = db_session.get(Sale, s["id"])
    assert sale.shipped_at is None
    assert db_session.query(InventoryMovement).filter_by(ref_type="sale", ref_id=s["id"]).count() == 0


def test_inventory_movements_filter(client, biz):
    resp = client.get("/api/v1/inventory/movements", headers=biz["h"],
                      params={"product_id": biz["prod"]}).json()
    assert resp["total"] >= 1
    assert all(m["product_id"] == biz["prod"] for m in resp["items"])
    assert resp["items"][0]["sku"] == "P-1"


# ── 보안/격리 ───────────────────────────────────────────

def test_sales_security(client, biz, db_session):
    s = _make_sale(client, biz["h"], biz["cust"])
    # 비인증 차단
    assert client.get("/api/v1/sales").status_code in (401, 422)
    # 비멤버 차단(404 — 존재 미노출)
    _register(client, "outsider@example.com")
    ot = _auth(client, "outsider@example.com")
    assert client.get("/api/v1/sales", headers=_h(ot, biz["ws"])).status_code == 404
    # 다른 WS에서 매출 조회 차단
    ws2 = client.post("/api/v1/workspaces", headers={"Authorization": f"Bearer {biz['token']}"},
                      json={"name": "다른사", "type": "COMPANY"}).json()["id"]
    assert client.get(f"/api/v1/sales/{s['id']}", headers=_h(biz["token"], ws2)).status_code == 404
    # viewer 수금 차단
    _register(client, "v@example.com")
    inv = client.post(f"/api/v1/workspaces/{biz['ws']}/invites",
                      headers={"Authorization": f"Bearer {biz['token']}"},
                      json={"email": "v@example.com", "role": "viewer"}).json()
    vt = _auth(client, "v@example.com")
    client.post(f"/api/v1/invites/{inv['token']}/accept", headers={"Authorization": f"Bearer {vt}"})
    assert client.get(f"/api/v1/sales/{s['id']}", headers=_h(vt, biz["ws"])).status_code == 200
    resp = client.post(f"/api/v1/sales/{s['id']}/payments", headers=_h(vt, biz["ws"]),
                       json={"paid_date": "2026-11-30", "amount": "100"})
    assert resp.status_code == 403
    # PERSONAL 워크스페이스 B2B 차단
    _register(client, "p@example.com", workspace_type="PERSONAL")
    pt = _auth(client, "p@example.com")
    pws = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {pt}"}).json()["workspaces"][0]["id"]
    assert client.get("/api/v1/sales", headers=_h(pt, pws)).status_code == 403
