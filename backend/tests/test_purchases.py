"""매입/발주/부분입고 API 테스트 (3단계-3).

검증: 발주 상태 전이·금액 서버 계산·부분 입고·초과 입고·멱등키·
재고 자동 증가·부분 실패 롤백·매입→매출 통합 흐름·워크스페이스 격리·권한.
"""
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient

from app.db.models.b2b import InventoryMovement, Purchase, PurchaseItem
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
    """COMPANY 워크스페이스 + 공급처 + 상품(재고 0)."""
    _register(client, "po-owner@example.com")
    token = _auth(client, "po-owner@example.com")
    ws_id = client.post("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"},
                        json={"name": "매입사", "type": "COMPANY"}).json()["id"]
    h = _h(token, ws_id)
    supplier = client.post("/api/v1/customers", headers=h, json={"name": "공급처A"}).json()
    prod = client.post("/api/v1/products", headers=h,
                       json={"sku": "PO-1", "name": "부품1", "price": "1000"}).json()
    prod2 = client.post("/api/v1/products", headers=h,
                        json={"sku": "PO-2", "name": "부품2", "price": "2000"}).json()
    return {"token": token, "ws": ws_id, "h": h,
            "supplier": supplier["id"], "prod": prod["id"], "prod2": prod2["id"]}


def _make_po(client, h, supplier, items=None):
    body = {"customer_id": supplier, "items": items or
            [{"product_id": None, "description": "자재", "qty": "10", "unit_price": "5000"}]}
    resp = client.post("/api/v1/purchases", headers=h, json=body)
    assert resp.status_code == 201, resp.text
    return resp.json()


def _confirm(client, h, po_id):
    resp = client.post(f"/api/v1/purchases/{po_id}/confirm", headers=h)
    assert resp.status_code == 200, resp.text
    return resp.json()


def _receive(client, h, po_id, items, date="2026-12-01", headers=None):
    return client.post(f"/api/v1/purchases/{po_id}/receipts", headers=headers or h,
                       json={"received_date": date, "items": items})


def _stock(client, h, product_id):
    rows = client.get(f"/api/v1/inventory/{product_id}", headers=h).json()
    return Decimal(rows[0]["quantity"]) if rows else Decimal("0")


# ── 발주 생성/조회 ──────────────────────────────────────

def test_po_create_amounts_server_side(client, biz):
    po = _make_po(client, biz["h"], biz["supplier"], items=[
        {"product_id": biz["prod"], "qty": "10", "unit_price": "1000"},
        {"description": "운임", "qty": "1", "unit_price": "3000"},
    ])
    assert po["status"] == "draft"
    assert Decimal(po["supply_amount"]) == Decimal("13000")
    assert Decimal(po["tax_amount"]) == Decimal("1300")
    assert Decimal(po["total_amount"]) == Decimal("14300")
    assert po["doc_no"].startswith("PO-")
    assert po["items"][0]["received_qty"] == "0.000"
    assert po["items"][0]["remaining_qty"] == "10.000"
    assert po["supplier_name"] == "공급처A"


def test_po_doc_no_and_duplicate(client, biz):
    p1, p2 = _make_po(client, biz["h"], biz["supplier"]), _make_po(client, biz["h"], biz["supplier"])
    assert p1["doc_no"] != p2["doc_no"]
    body = {"customer_id": biz["supplier"], "doc_no": "PO-CUSTOM",
            "items": [{"description": "x", "qty": "1", "unit_price": "1"}]}
    assert client.post("/api/v1/purchases", headers=biz["h"], json=body).status_code == 201
    resp = client.post("/api/v1/purchases", headers=biz["h"], json=body)
    assert resp.status_code == 409 and resp.json()["code"] == "DUPLICATE"


def test_po_wrong_refs_blocked(client, biz):
    ws2 = client.post("/api/v1/workspaces", headers={"Authorization": f"Bearer {biz['token']}"},
                      json={"name": "다른사", "type": "COMPANY"}).json()["id"]
    h2 = _h(biz["token"], ws2)
    sup2 = client.post("/api/v1/customers", headers=h2, json={"name": "다른공급처"}).json()
    resp = client.post("/api/v1/purchases", headers=biz["h"],
                       json={"customer_id": sup2["id"],
                             "items": [{"description": "x", "qty": "1", "unit_price": "1"}]})
    assert resp.status_code == 404
    prod2 = client.post("/api/v1/products", headers=h2, json={"sku": "X", "name": "x"}).json()
    resp = client.post("/api/v1/purchases", headers=biz["h"],
                       json={"customer_id": biz["supplier"],
                             "items": [{"product_id": prod2["id"], "qty": "1", "unit_price": "1"}]})
    assert resp.status_code == 404


def test_po_list_filters(client, biz):
    _make_po(client, biz["h"], biz["supplier"])
    po = _make_po(client, biz["h"], biz["supplier"])
    _confirm(client, biz["h"], po["id"])
    assert client.get("/api/v1/purchases", headers=biz["h"]).json()["total"] == 2
    assert client.get("/api/v1/purchases", headers=biz["h"],
                      params={"status": "draft"}).json()["total"] == 1
    # 미입고 발주: 확정된 1건만
    pending = client.get("/api/v1/purchases/pending", headers=biz["h"]).json()
    assert pending["total"] == 1 and pending["items"][0]["id"] == po["id"]


# ── 상태 전이 ───────────────────────────────────────────

def test_confirm_and_edit_rules(client, biz):
    po = _make_po(client, biz["h"], biz["supplier"])
    # draft 수정 가능
    assert client.patch(f"/api/v1/purchases/{po['id']}", headers=biz["h"],
                        json={"memo": "수정"}).status_code == 200
    _confirm(client, biz["h"], po["id"])
    # 중복 확정 차단
    resp = client.post(f"/api/v1/purchases/{po['id']}/confirm", headers=biz["h"])
    assert resp.status_code == 422 and resp.json()["code"] == "INVALID_STATE"
    # 확정 후 품목 수정 차단
    resp = client.patch(f"/api/v1/purchases/{po['id']}", headers=biz["h"],
                        json={"items": [{"description": "x", "qty": "1", "unit_price": "1"}]})
    assert resp.status_code == 422


def test_cancel_rules(client, biz):
    # draft 취소
    po = _make_po(client, biz["h"], biz["supplier"])
    assert client.post(f"/api/v1/purchases/{po['id']}/cancel", headers=biz["h"]).json()["status"] == "cancelled"
    # 취소된 발주 입고 차단
    item_id = po["items"][0]["id"]
    resp = _receive(client, biz["h"], po["id"], [{"purchase_item_id": item_id, "qty": "1"}])
    assert resp.status_code == 422
    # ordered + 입고 없음 → 취소 가능
    po2 = _make_po(client, biz["h"], biz["supplier"])
    _confirm(client, biz["h"], po2["id"])
    assert client.post(f"/api/v1/purchases/{po2['id']}/cancel", headers=biz["h"]).status_code == 200


def test_po_history(client, biz):
    po = _make_po(client, biz["h"], biz["supplier"])
    _confirm(client, biz["h"], po["id"])
    hist = client.get(f"/api/v1/purchases/{po['id']}/history", headers=biz["h"]).json()
    actions = [x["action"] for x in hist]
    assert "purchase.create" in actions and "purchase.confirm" in actions


# ── 입고 ────────────────────────────────────────────────

def test_receive_full_and_partial(client, biz):
    po = _make_po(client, biz["h"], biz["supplier"], items=[
        {"product_id": biz["prod"], "qty": "100", "unit_price": "1000"}])
    item_id = po["items"][0]["id"]

    # draft 상태 입고 차단
    resp = _receive(client, biz["h"], po["id"], [{"purchase_item_id": item_id, "qty": "10"}])
    assert resp.status_code == 422
    _confirm(client, biz["h"], po["id"])

    # 1차 부분 입고 40 → 재고 40, partially_received
    resp = _receive(client, biz["h"], po["id"], [{"purchase_item_id": item_id, "qty": "40"}])
    assert resp.status_code == 201, resp.text
    detail = client.get(f"/api/v1/purchases/{po['id']}", headers=biz["h"]).json()
    assert detail["status"] == "partially_received"
    assert detail["items"][0]["received_qty"] == "40.000"
    assert detail["items"][0]["remaining_qty"] == "60.000"
    assert _stock(client, biz["h"], biz["prod"]) == Decimal("40")

    # 2차 입고 60 → 전체 입고 완료, 재고 100
    resp = _receive(client, biz["h"], po["id"], [{"purchase_item_id": item_id, "qty": "60"}])
    assert resp.status_code == 201
    detail = client.get(f"/api/v1/purchases/{po['id']}", headers=biz["h"]).json()
    assert detail["status"] == "received"
    assert _stock(client, biz["h"], biz["prod"]) == Decimal("100")

    # 입고 내역 조회
    receipts = client.get(f"/api/v1/purchases/{po['id']}/receipts", headers=biz["h"]).json()
    assert len(receipts) == 2
    # 입고 완료 후 추가 입고 차단
    resp = _receive(client, biz["h"], po["id"], [{"purchase_item_id": item_id, "qty": "1"}])
    assert resp.status_code == 422
    # 입고 이력 있는 발주 취소 차단
    resp = client.post(f"/api/v1/purchases/{po['id']}/cancel", headers=biz["h"])
    assert resp.status_code == 409 and resp.json()["code"] == "PURCHASE_HAS_RECEIPTS"


def test_receive_multi_items_all_required(client, biz):
    """여러 품목 발주 — 모든 품목 입고 완료 시에만 received."""
    po = _make_po(client, biz["h"], biz["supplier"], items=[
        {"product_id": biz["prod"], "qty": "10", "unit_price": "1000"},
        {"product_id": biz["prod2"], "qty": "5", "unit_price": "2000"}])
    _confirm(client, biz["h"], po["id"])
    i1, i2 = po["items"][0]["id"], po["items"][1]["id"]

    _receive(client, biz["h"], po["id"], [{"purchase_item_id": i1, "qty": "10"}])
    detail = client.get(f"/api/v1/purchases/{po['id']}", headers=biz["h"]).json()
    assert detail["status"] == "partially_received"  # 두 번째 품목 미입고
    _receive(client, biz["h"], po["id"], [{"purchase_item_id": i2, "qty": "5"}])
    detail = client.get(f"/api/v1/purchases/{po['id']}", headers=biz["h"]).json()
    assert detail["status"] == "received"


def test_receive_exceeded_and_wrong_item(client, biz):
    po = _make_po(client, biz["h"], biz["supplier"], items=[
        {"product_id": biz["prod"], "qty": "10", "unit_price": "1000"}])
    _confirm(client, biz["h"], po["id"])
    item_id = po["items"][0]["id"]

    # 초과 입고 차단
    resp = _receive(client, biz["h"], po["id"], [{"purchase_item_id": item_id, "qty": "11"}])
    assert resp.status_code == 400 and resp.json()["code"] == "RECEIPT_EXCEEDED"
    assert _stock(client, biz["h"], biz["prod"]) == Decimal("0")

    # 누적 초과: 8 입고 후 3 입고 → 11 > 10 차단
    _receive(client, biz["h"], po["id"], [{"purchase_item_id": item_id, "qty": "8"}])
    resp = _receive(client, biz["h"], po["id"], [{"purchase_item_id": item_id, "qty": "3"}])
    assert resp.status_code == 400 and resp.json()["code"] == "RECEIPT_EXCEEDED"

    # 다른 발주서의 품목 참조 차단
    po2 = _make_po(client, biz["h"], biz["supplier"], items=[
        {"product_id": biz["prod"], "qty": "5", "unit_price": "1000"}])
    resp = _receive(client, biz["h"], po["id"], [{"purchase_item_id": po2["items"][0]["id"], "qty": "1"}])
    assert resp.status_code == 404


def test_receive_idempotency(client, biz):
    po = _make_po(client, biz["h"], biz["supplier"], items=[
        {"product_id": biz["prod"], "qty": "10", "unit_price": "1000"}])
    _confirm(client, biz["h"], po["id"])
    item_id = po["items"][0]["id"]
    body = [{"purchase_item_id": item_id, "qty": "5"}]
    kh = _h(biz["token"], biz["ws"], {"Idempotency-Key": "rcpt-1"})

    r1 = _receive(client, biz["h"], po["id"], body, headers=kh)
    assert r1.status_code == 201
    r2 = _receive(client, biz["h"], po["id"], body, headers=kh)
    assert r2.status_code in (200, 201) and r2.json()["id"] == r1.json()["id"]
    # 중복 입고 안 됨 — 재고 5, receipts 1건
    assert _stock(client, biz["h"], biz["prod"]) == Decimal("5")
    assert len(client.get(f"/api/v1/purchases/{po['id']}/receipts", headers=biz["h"]).json()) == 1
    # 동일 키 + 다른 내용 → 409
    resp = _receive(client, biz["h"], po["id"], [{"purchase_item_id": item_id, "qty": "3"}], headers=kh)
    assert resp.status_code == 409 and resp.json()["code"] == "IDEMPOTENCY_CONFLICT"


def test_receive_partial_failure_rolls_back(client, biz, db_session):
    """다중 품목 입고 중 일부 실패 → 전체 롤백(재고·누적·receipt)."""
    po = _make_po(client, biz["h"], biz["supplier"], items=[
        {"product_id": biz["prod"], "qty": "10", "unit_price": "1000"},
        {"product_id": biz["prod2"], "qty": "5", "unit_price": "2000"}])
    _confirm(client, biz["h"], po["id"])
    i1, i2 = po["items"][0]["id"], po["items"][1]["id"]

    # 첫 품목 OK, 두 번째 초과 → 전체 롤백
    resp = _receive(client, biz["h"], po["id"], [
        {"purchase_item_id": i1, "qty": "5"},
        {"purchase_item_id": i2, "qty": "99"},  # 잔여 5 초과
    ])
    assert resp.status_code == 400 and resp.json()["code"] == "RECEIPT_EXCEEDED"
    assert _stock(client, biz["h"], biz["prod"]) == Decimal("0")
    item1 = db_session.get(PurchaseItem, i1)
    assert item1.received_qty == Decimal("0")
    assert db_session.get(Purchase, po["id"]).status == "ordered"
    assert client.get(f"/api/v1/purchases/{po['id']}/receipts", headers=biz["h"]).json() == []


def test_receive_zero_qty_blocked(client, biz):
    po = _make_po(client, biz["h"], biz["supplier"], items=[
        {"product_id": biz["prod"], "qty": "10", "unit_price": "1000"}])
    _confirm(client, biz["h"], po["id"])
    resp = _receive(client, biz["h"], po["id"],
                    [{"purchase_item_id": po["items"][0]["id"], "qty": "0"}])
    assert resp.status_code == 422


def test_no_stock_change_before_receipt(client, biz):
    """발주 작성/확정 시 재고 미변경 — 실제 입고 시에만 증가."""
    po = _make_po(client, biz["h"], biz["supplier"], items=[
        {"product_id": biz["prod"], "qty": "50", "unit_price": "1000"}])
    assert _stock(client, biz["h"], biz["prod"]) == Decimal("0")
    _confirm(client, biz["h"], po["id"])
    assert _stock(client, biz["h"], biz["prod"]) == Decimal("0")


# ── 보안/격리 ───────────────────────────────────────────

def test_purchases_security(client, biz):
    po = _make_po(client, biz["h"], biz["supplier"])
    # 비인증 차단
    assert client.get("/api/v1/purchases").status_code in (401, 422)
    # 비멤버 차단(404)
    _register(client, "po-outsider@example.com")
    ot = _auth(client, "po-outsider@example.com")
    assert client.get("/api/v1/purchases", headers=_h(ot, biz["ws"])).status_code == 404
    # 다른 WS에서 발주 조회 차단
    ws2 = client.post("/api/v1/workspaces", headers={"Authorization": f"Bearer {biz['token']}"},
                      json={"name": "다른사", "type": "COMPANY"}).json()["id"]
    assert client.get(f"/api/v1/purchases/{po['id']}", headers=_h(biz["token"], ws2)).status_code == 404
    # viewer 쓰기 차단
    _register(client, "po-v@example.com")
    inv = client.post(f"/api/v1/workspaces/{biz['ws']}/invites",
                      headers={"Authorization": f"Bearer {biz['token']}"},
                      json={"email": "po-v@example.com", "role": "viewer"}).json()
    vt = _auth(client, "po-v@example.com")
    client.post(f"/api/v1/invites/{inv['token']}/accept", headers={"Authorization": f"Bearer {vt}"})
    assert client.get(f"/api/v1/purchases/{po['id']}", headers=_h(vt, biz["ws"])).status_code == 200
    resp = client.post("/api/v1/purchases", headers=_h(vt, biz["ws"]),
                       json={"customer_id": biz["supplier"],
                             "items": [{"description": "x", "qty": "1", "unit_price": "1"}]})
    assert resp.status_code == 403
    # PERSONAL WS 차단
    _register(client, "po-p@example.com", workspace_type="PERSONAL")
    pt = _auth(client, "po-p@example.com")
    pws = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {pt}"}).json()["workspaces"][0]["id"]
    assert client.get("/api/v1/purchases", headers=_h(pt, pws)).status_code == 403


# ── 통합 흐름: 매입 → 입고 → 매출 → 출고 → 수금 ─────────

def test_full_business_flow(client, biz, db_session):
    """공급처 입고 100 → 매출 30 출고 → 수금 — 재고 70, 정합성 검증."""
    cust = client.post("/api/v1/customers", headers=biz["h"], json={"name": "판매처B"}).json()

    # 1. 발주 100개 → 확정 → 2회 부분 입고
    po = _make_po(client, biz["h"], biz["supplier"], items=[
        {"product_id": biz["prod"], "qty": "100", "unit_price": "1000"}])
    _confirm(client, biz["h"], po["id"])
    iid = po["items"][0]["id"]
    _receive(client, biz["h"], po["id"], [{"purchase_item_id": iid, "qty": "40"}])
    assert _stock(client, biz["h"], biz["prod"]) == Decimal("40")
    _receive(client, biz["h"], po["id"], [{"purchase_item_id": iid, "qty": "60"}])
    detail = client.get(f"/api/v1/purchases/{po['id']}", headers=biz["h"]).json()
    assert detail["status"] == "received" and _stock(client, biz["h"], biz["prod"]) == Decimal("100")

    # 2. 매출 30개 → 확정 → 출고 → 재고 70
    sale = client.post("/api/v1/sales", headers=biz["h"], json={
        "customer_id": cust["id"],
        "items": [{"product_id": biz["prod"], "qty": "30", "unit_price": "2000"}],
    }).json()
    client.post(f"/api/v1/sales/{sale['id']}/issue", headers=biz["h"])
    client.post(f"/api/v1/sales/{sale['id']}/ship", headers=biz["h"])
    assert _stock(client, biz["h"], biz["prod"]) == Decimal("70")

    # 3. 부분 수금 → 전액 수금
    total = Decimal(sale["total_amount"])
    client.post(f"/api/v1/sales/{sale['id']}/payments", headers=biz["h"],
                json={"paid_date": "2026-12-02", "amount": str(total / 2)})
    client.post(f"/api/v1/sales/{sale['id']}/payments", headers=biz["h"],
                json={"paid_date": "2026-12-03", "amount": str(total / 2)})
    sale = client.get(f"/api/v1/sales/{sale['id']}", headers=biz["h"]).json()
    assert sale["status"] == "paid"

    # 4. 변동 이력 정합성 — in 2건(+40,+60), out 1건(-30) → 합계 +70
    movs = db_session.query(InventoryMovement).filter_by(product_id=biz["prod"]).all()
    in_qty = sum(m.qty for m in movs if m.movement_type == "in")
    out_qty = sum(m.qty for m in movs if m.movement_type == "out")
    assert in_qty == Decimal("100") and out_qty == Decimal("-30")
    assert _stock(client, biz["h"], biz["prod"]) == Decimal("70")

    # 5. 감사 로그 — 발주/입고/출고 행위 기록
    po_hist = client.get(f"/api/v1/purchases/{po['id']}/history", headers=biz["h"]).json()
    assert any(x["action"] == "purchase.receive" for x in po_hist)
    sale_hist = client.get(f"/api/v1/sales/{sale['id']}/history", headers=biz["h"]).json()
    assert any(x["action"] == "sale.ship" for x in sale_hist)
