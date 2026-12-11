"""B2B ERP API 테스트 — 거래처/상품/경비/재고.

검증 항목: CRUD, 페이지네이션, 워크스페이스 격리(교차 접근 차단),
X-Workspace-Id 필수, 모듈 비활성 차단, viewer 쓰기 403, PERSONAL 워크스페이스 B2B 차단.
"""
import pytest
from fastapi.testclient import TestClient

from app.db.models.b2b import Customer, ExpenseCategory
from app.db.session import get_db
from app.main import app


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client, email, **kw):
    client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "password123", "display_name": "user", **kw},
    )


def _auth(client, email):
    token = client.post(
        "/api/v1/auth/login", json={"email": email, "password": "password123"}
    ).json()["access_token"]
    return token


def _ws(client, token, name="테스트사", type_="COMPANY"):
    resp = client.post("/api/v1/workspaces", headers={"Authorization": f"Bearer {token}"},
                       json={"name": name, "type": type_})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _h(token, ws_id):
    return {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(ws_id)}


@pytest.fixture()
def biz_ws(client):
    """COMPANY 워크스페이스 + owner 토큰."""
    _register(client, "owner@example.com")
    token = _auth(client, "owner@example.com")
    ws_id = _ws(client, token)
    return token, ws_id


# ── 공통 규칙 ────────────────────────────────────────────

def test_workspace_id_header_required(client, biz_ws):
    token, _ = biz_ws
    resp = client.get("/api/v1/customers", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 422


def test_b2b_forbidden_on_personal_ws(client):
    _register(client, "p@example.com", workspace_type="PERSONAL")
    token = _auth(client, "p@example.com")
    ws_id = client.get("/api/v1/auth/me", headers={"Authorization": f"Bearer {token}"}).json()["workspaces"][0]["id"]
    resp = client.get("/api/v1/customers", headers=_h(token, ws_id))
    assert resp.status_code == 403 and resp.json()["code"] == "MODULE_DISABLED"


def test_module_disabled_403(client, biz_ws):
    token, ws_id = biz_ws
    client.put(f"/api/v1/workspaces/{ws_id}/modules/customers",
               headers={"Authorization": f"Bearer {token}"}, json={"enabled": False})
    resp = client.get("/api/v1/customers", headers=_h(token, ws_id))
    assert resp.status_code == 403 and resp.json()["code"] == "MODULE_DISABLED"


def test_viewer_write_forbidden(client, biz_ws):
    token, ws_id = biz_ws
    _register(client, "v@example.com")
    inv = client.post(f"/api/v1/workspaces/{ws_id}/invites",
                      headers={"Authorization": f"Bearer {token}"},
                      json={"email": "v@example.com", "role": "viewer"}).json()
    vtoken = _auth(client, "v@example.com")
    client.post(f"/api/v1/invites/{inv['token']}/accept", headers={"Authorization": f"Bearer {vtoken}"})

    # viewer 조회는 가능
    assert client.get("/api/v1/customers", headers=_h(vtoken, ws_id)).status_code == 200
    # 쓰기는 403
    resp = client.post("/api/v1/customers", headers=_h(vtoken, ws_id), json={"name": "거래처"})
    assert resp.status_code == 403


# ── 거래처 ──────────────────────────────────────────────

def test_customer_crud(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    resp = client.post("/api/v1/customers", headers=h,
                       json={"name": "주식회사 테스트", "type": "corp", "biz_no": "123-45-67890", "ceo": "홍길동"})
    assert resp.status_code == 201, resp.text
    cid = resp.json()["id"]

    assert client.get(f"/api/v1/customers/{cid}", headers=h).json()["biz_no"] == "123-45-67890"

    resp = client.patch(f"/api/v1/customers/{cid}", headers=h, json={"memo": "VIP"})
    assert resp.status_code == 200 and resp.json()["memo"] == "VIP"

    assert client.delete(f"/api/v1/customers/{cid}", headers=h).status_code == 204
    assert client.get(f"/api/v1/customers/{cid}", headers=h).status_code == 404


def test_customer_list_pagination_filter(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    for i in range(5):
        client.post("/api/v1/customers", headers=h, json={"name": f"거래처{i}"})
    resp = client.get("/api/v1/customers", headers=h, params={"page": 2, "size": 2}).json()
    assert resp["total"] == 5 and len(resp["items"]) == 2 and resp["page"] == 2
    resp = client.get("/api/v1/customers", headers=h, params={"q": "거래처3"}).json()
    assert resp["total"] == 1


def test_cross_workspace_isolation(client, biz_ws):
    token, ws_id = biz_ws
    cid = client.post("/api/v1/customers", headers=_h(token, ws_id),
                      json={"name": "A사"}).json()["id"]
    # 다른 워크스페이스에서는 보이지 않음
    ws2 = _ws(client, token, name="다른회사")
    assert client.get(f"/api/v1/customers/{cid}", headers=_h(token, ws2)).status_code == 404
    resp = client.get("/api/v1/customers", headers=_h(token, ws2)).json()
    assert resp["total"] == 0
    # 다른 사용자 워크스페이스도 접근 불가
    _register(client, "other@example.com")
    ot = _auth(client, "other@example.com")
    assert client.get("/api/v1/customers", headers=_h(ot, ws_id)).status_code == 404


# ── 상품 ────────────────────────────────────────────────

def test_product_crud_and_sku_unique(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    resp = client.post("/api/v1/products", headers=h,
                       json={"sku": "P-001", "name": "볼트", "price": "1500.00", "safety_stock": 10})
    assert resp.status_code == 201
    pid = resp.json()["id"]

    resp = client.post("/api/v1/products", headers=h, json={"sku": "P-001", "name": "중복"})
    assert resp.status_code == 409 and resp.json()["code"] == "DUPLICATE"

    # sku 변경 시에도 중복 검증
    client.post("/api/v1/products", headers=h, json={"sku": "P-002", "name": "너트"})
    resp = client.patch(f"/api/v1/products/{pid}", headers=h, json={"sku": "P-002"})
    assert resp.status_code == 409

    resp = client.patch(f"/api/v1/products/{pid}", headers=h, json={"name": "육각볼트"})
    assert resp.status_code == 200 and resp.json()["name"] == "육각볼트"

    # 다른 워크스페이스에서는 같은 sku 허용
    ws2 = _ws(client, token, name="다른회사")
    resp = client.post("/api/v1/products", headers=_h(token, ws2), json={"sku": "P-001", "name": "볼트"})
    assert resp.status_code == 201


# ── 경비 ────────────────────────────────────────────────

def test_expense_categories_seed_and_create(client, biz_ws, db_session):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    cats = client.get("/api/v1/expense-categories", headers=h).json()
    system_names = {c["name"] for c in cats if c["is_system"]}
    assert {"식비", "교통비"} <= system_names  # 시스템 분류 지연 시드 확인

    resp = client.post("/api/v1/expense-categories", headers=h, json={"name": "마케팅비"})
    assert resp.status_code == 201
    assert db_session.query(ExpenseCategory).filter_by(name="마케팅비").one().workspace_id == ws_id


def test_expense_crud_and_validation(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    cat_id = client.get("/api/v1/expense-categories", headers=h).json()[0]["id"]

    resp = client.post("/api/v1/expenses", headers=h,
                       json={"category_id": cat_id, "expense_date": "2026-11-27",
                             "amount": "35000", "payee": "식당", "memo": "회식"})
    assert resp.status_code == 201, resp.text
    eid = resp.json()["id"]
    assert resp.json()["category_name"]

    # 날짜 필터
    resp = client.get("/api/v1/expenses", headers=h,
                      params={"from": "2026-11-01", "to": "2026-11-30"}).json()
    assert resp["total"] == 1
    resp = client.get("/api/v1/expenses", headers=h, params={"from": "2026-12-01"}).json()
    assert resp["total"] == 0

    # 존재하지 않는 분류 / 다른 WS 분류는 422
    resp = client.post("/api/v1/expenses", headers=h,
                       json={"category_id": 99999, "expense_date": "2026-11-27", "amount": "1000"})
    assert resp.status_code == 422

    assert client.delete(f"/api/v1/expenses/{eid}", headers=h).status_code == 204


def test_expense_cross_ws_category_blocked(client, biz_ws):
    token, ws_id = biz_ws
    ws2 = _ws(client, token, name="다른회사")
    cat = client.post("/api/v1/expense-categories", headers=_h(token, ws2),
                      json={"name": "전용분류"}).json()
    resp = client.post("/api/v1/expenses", headers=_h(token, ws_id),
                       json={"category_id": cat["id"], "expense_date": "2026-11-27", "amount": "1000"})
    assert resp.status_code == 422  # 다른 WS 사용자 정의 분류 사용 불가


# ── 재고 ────────────────────────────────────────────────

def test_inventory_empty(client, biz_ws):
    token, ws_id = biz_ws
    resp = client.get("/api/v1/inventory", headers=_h(token, ws_id))
    assert resp.status_code == 200 and resp.json() == []


# ── 5B 백엔드 보완: 삭제 보호·유형 필터·경비 검색/합계 ──────────

def _mk_product(client, h, sku="P-001", name="상품A"):
    resp = client.post("/api/v1/products", headers=h,
                       json={"sku": sku, "name": name, "price": "1000"})
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def _mk_sale(client, h, customer_id, product_id):
    resp = client.post("/api/v1/sales", headers=h, json={
        "customer_id": customer_id,
        "items": [{"product_id": product_id, "qty": "1", "unit_price": "1000"}],
    })
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_customer_type_filter(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    client.post("/api/v1/customers", headers=h, json={"name": "법인A", "type": "corp"})
    client.post("/api/v1/customers", headers=h, json={"name": "개인B", "type": "individual"})
    resp = client.get("/api/v1/customers", headers=h, params={"type": "corp"}).json()
    assert resp["total"] == 1 and resp["items"][0]["name"] == "법인A"
    resp = client.get("/api/v1/customers", headers=h, params={"type": "individual"}).json()
    assert resp["total"] == 1 and resp["items"][0]["name"] == "개인B"


def test_customer_delete_blocked_with_sales(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    cid = client.post("/api/v1/customers", headers=h, json={"name": "매출처"}).json()["id"]
    pid = _mk_product(client, h)
    _mk_sale(client, h, cid, pid)
    resp = client.delete(f"/api/v1/customers/{cid}", headers=h)
    assert resp.status_code == 409 and resp.json()["code"] == "CUSTOMER_HAS_TRANSACTIONS"
    # 비활성화는 가능
    resp = client.patch(f"/api/v1/customers/{cid}", headers=h, json={"is_active": False})
    assert resp.status_code == 200 and resp.json()["is_active"] is False


def test_customer_delete_blocked_with_purchases(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    cid = client.post("/api/v1/customers", headers=h, json={"name": "공급처"}).json()["id"]
    pid = _mk_product(client, h)
    resp = client.post("/api/v1/purchases", headers=h, json={
        "customer_id": cid,
        "items": [{"product_id": pid, "qty": "1", "unit_price": "500"}],
    })
    assert resp.status_code == 201, resp.text
    resp = client.delete(f"/api/v1/customers/{cid}", headers=h)
    assert resp.status_code == 409 and resp.json()["code"] == "CUSTOMER_HAS_TRANSACTIONS"


def test_customer_delete_allowed_without_transactions(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    cid = client.post("/api/v1/customers", headers=h, json={"name": "이력없음"}).json()["id"]
    assert client.delete(f"/api/v1/customers/{cid}", headers=h).status_code == 204


def test_product_delete_blocked_with_transactions(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    cid = client.post("/api/v1/customers", headers=h, json={"name": "매출처"}).json()["id"]
    pid = _mk_product(client, h)
    _mk_sale(client, h, cid, pid)
    resp = client.delete(f"/api/v1/products/{pid}", headers=h)
    assert resp.status_code == 409 and resp.json()["code"] == "PRODUCT_HAS_TRANSACTIONS"
    # 미사용 상품은 삭제 가능
    pid2 = _mk_product(client, h, sku="P-002", name="미사용")
    assert client.delete(f"/api/v1/products/{pid2}", headers=h).status_code == 204


def _expense_categories(client, h):
    return client.get("/api/v1/expense-categories", headers=h).json()


def test_expense_search_and_summary(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    cats = _expense_categories(client, h)
    cat_id = cats[0]["id"]
    client.post("/api/v1/expenses", headers=h, json={
        "category_id": cat_id, "expense_date": "2026-01-05", "amount": "10000",
        "payee": "문구점", "memo": "사무용 펜"})
    client.post("/api/v1/expenses", headers=h, json={
        "category_id": cat_id, "expense_date": "2026-01-10", "amount": "30000",
        "payee": "택시", "memo": "출장 이동"})
    client.post("/api/v1/expenses", headers=h, json={
        "category_id": cat_id, "expense_date": "2026-02-01", "amount": "5000",
        "payee": "문구점", "memo": "노트"})

    # payee 검색 — 페이지 무관 전체 범위
    resp = client.get("/api/v1/expenses", headers=h, params={"q": "문구점"}).json()
    assert resp["total"] == 2
    resp = client.get("/api/v1/expenses", headers=h, params={"q": "출장"}).json()
    assert resp["total"] == 1

    # 합계 — 필터 범위 전체 기준
    resp = client.get("/api/v1/expenses/summary", headers=h).json()
    assert resp["count"] == 3 and float(resp["total_amount"]) == 45000.0
    resp = client.get("/api/v1/expenses/summary", headers=h, params={"q": "문구점"}).json()
    assert resp["count"] == 2 and float(resp["total_amount"]) == 15000.0
    resp = client.get("/api/v1/expenses/summary", headers=h,
                      params={"from": "2026-01-01", "to": "2026-01-31"}).json()
    assert resp["count"] == 2 and float(resp["total_amount"]) == 40000.0

    # 합계는 페이지네이션과 무관 — size=1이어도 전체 합계
    client.get("/api/v1/expenses", headers=h, params={"size": 1})
    resp = client.get("/api/v1/expenses/summary", headers=h).json()
    assert float(resp["total_amount"]) == 45000.0


# ── 5C 스키마 보완: 거래처 역할·상품 확장·경비-거래처 ──────────

def test_customer_relation_role_validation(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    # 역할 지정 생성
    r = client.post("/api/v1/customers", headers=h, json={"name": "고객A", "relation": "customer"})
    assert r.status_code == 201 and r.json()["relation"] == "customer"
    cust_id = r.json()["id"]
    r = client.post("/api/v1/customers", headers=h, json={"name": "공급B", "relation": "supplier"})
    supp_id = r.json()["id"]
    pid = _mk_product(client, h, sku="R-1", name="역할상품")

    # 고객사 전용은 매입에 사용 불가
    r = client.post("/api/v1/purchases", headers=h, json={
        "customer_id": cust_id, "items": [{"product_id": pid, "qty": "1", "unit_price": "100"}]})
    assert r.status_code == 422 and r.json()["code"] == "CUSTOMER_ROLE_MISMATCH"
    # 공급업체 전용은 매출에 사용 불가
    r = client.post("/api/v1/sales", headers=h, json={
        "customer_id": supp_id, "items": [{"product_id": pid, "qty": "1", "unit_price": "100"}]})
    assert r.status_code == 422 and r.json()["code"] == "CUSTOMER_ROLE_MISMATCH"
    # 레거시(NULL) 거래처는 양쪽 허용
    r = client.post("/api/v1/customers", headers=h, json={"name": "레거시C"})
    legacy_id = r.json()["id"]
    assert client.post("/api/v1/sales", headers=h, json={
        "customer_id": legacy_id, "items": [{"product_id": pid, "qty": "1", "unit_price": "100"}]}).status_code == 201
    assert client.post("/api/v1/purchases", headers=h, json={
        "customer_id": legacy_id, "items": [{"product_id": pid, "qty": "1", "unit_price": "100"}]}).status_code == 201

    # relation 필터 — customer 조회 시 both/NULL 포함, supplier 전용은 제외
    r = client.get("/api/v1/customers", headers=h, params={"relation": "customer"}).json()
    names = [i["name"] for i in r["items"]]
    assert "고객A" in names and "레거시C" in names and "공급B" not in names


def test_customer_relation_change_conflict(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    cid = client.post("/api/v1/customers", headers=h, json={"name": "매출있음", "relation": "both"}).json()["id"]
    pid = _mk_product(client, h, sku="R-2", name="상품2")
    _mk_sale(client, h, cid, pid)
    # 매출 이력 있으면 supplier 전용 변경 불가
    r = client.patch(f"/api/v1/customers/{cid}", headers=h, json={"relation": "supplier"})
    assert r.status_code == 409 and r.json()["code"] == "CUSTOMER_ROLE_CONFLICT"
    # customer/both로는 변경 가능
    assert client.patch(f"/api/v1/customers/{cid}", headers=h, json={"relation": "customer"}).status_code == 200


def test_product_extended_fields(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    r = client.post("/api/v1/products", headers=h, json={
        "sku": "X-1", "name": "확장상품", "price": "100",
        "description": "상세 설명", "track_inventory": False})
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["description"] == "상세 설명" and body["track_inventory"] is False and body["is_active"] is True

    # 비활성 상품은 신규 매출 등록 불가
    pid = body["id"]
    assert client.patch(f"/api/v1/products/{pid}", headers=h, json={"is_active": False}).status_code == 200
    cid = client.post("/api/v1/customers", headers=h, json={"name": "비활성테스트처"}).json()["id"]
    r = client.post("/api/v1/sales", headers=h, json={
        "customer_id": cid, "items": [{"product_id": pid, "qty": "1", "unit_price": "100"}]})
    assert r.status_code == 422 and r.json()["code"] == "INACTIVE_PRODUCT"

    # 재고 미관리 상품은 재고 조정 불가
    r = client.post("/api/v1/inventory/adjustments", headers=h,
                    json={"product_id": pid, "qty": "5", "reason": "테스트"})
    assert r.status_code == 422 and r.json()["code"] == "INVENTORY_NOT_TRACKED"


def test_track_inventory_change_locked(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    pid = _mk_product(client, h, sku="X-2", name="이력상품")
    cid = client.post("/api/v1/customers", headers=h, json={"name": "이력처"}).json()["id"]
    _mk_sale(client, h, cid, pid)
    # 거래 이력 있는 상품은 track_inventory 변경 불가
    r = client.patch(f"/api/v1/products/{pid}", headers=h, json={"track_inventory": False})
    assert r.status_code == 409 and r.json()["code"] == "TRACK_INVENTORY_LOCKED"
    # 이력 없는 상품은 변경 가능
    pid2 = _mk_product(client, h, sku="X-3", name="무이력")
    assert client.patch(f"/api/v1/products/{pid2}", headers=h, json={"track_inventory": False}).status_code == 200


def test_untracked_product_sale_ship_no_inventory(client, biz_ws):
    """재고 미관리 상품만 포함된 매출 — 출고 시 재고 변동 없이 출고 완료."""
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    pid = client.post("/api/v1/products", headers=h, json={
        "sku": "SVC-1", "name": "서비스상품", "price": "500", "track_inventory": False}).json()["id"]
    cid = client.post("/api/v1/customers", headers=h, json={"name": "서비스고객"}).json()["id"]
    sale_id = _mk_sale(client, h, cid, pid)
    assert client.post(f"/api/v1/sales/{sale_id}/issue", headers=h).status_code == 200
    r = client.post(f"/api/v1/sales/{sale_id}/ship", headers=h)
    assert r.status_code == 200 and r.json()["shipped_at"] is not None
    # 재고 변동 이력 없음
    mv = client.get("/api/v1/inventory/movements", headers=h).json()
    assert mv["total"] == 0


def test_untracked_product_mixed_ship(client, biz_ws):
    """혼합 매출 — 관리 상품만 재고 차감, 미관리 상품은 건너뜀."""
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    tracked = _mk_product(client, h, sku="T-1", name="관리상품")
    untracked = client.post("/api/v1/products", headers=h, json={
        "sku": "T-2", "name": "미관리상품", "price": "100", "track_inventory": False}).json()["id"]
    # 재고 확보 — 수동 조정
    client.post("/api/v1/inventory/adjustments", headers=h,
                json={"product_id": tracked, "qty": "10", "reason": "초기"})
    cid = client.post("/api/v1/customers", headers=h, json={"name": "혼합고객"}).json()["id"]
    r = client.post("/api/v1/sales", headers=h, json={
        "customer_id": cid, "items": [
            {"product_id": tracked, "qty": "3", "unit_price": "100"},
            {"product_id": untracked, "qty": "1", "unit_price": "500"},
        ]})
    sale_id = r.json()["id"]
    client.post(f"/api/v1/sales/{sale_id}/issue", headers=h)
    assert client.post(f"/api/v1/sales/{sale_id}/ship", headers=h).status_code == 200
    # 관리 상품만 차감: 10 - 3 = 7
    inv = client.get("/api/v1/inventory", headers=h).json()
    qty = next(i["quantity"] for i in inv if i["product_id"] == tracked)
    assert float(qty) == 7.0


def test_expense_customer_link(client, biz_ws):
    token, ws_id = biz_ws
    h = _h(token, ws_id)
    cats = client.get("/api/v1/expense-categories", headers=h).json()
    cid = client.post("/api/v1/customers", headers=h, json={"name": "경비거래처"}).json()["id"]
    # 거래처 연결 경비 등록
    r = client.post("/api/v1/expenses", headers=h, json={
        "category_id": cats[0]["id"], "expense_date": "2026-12-01", "amount": "5000",
        "customer_id": cid, "payee": "테스트"})
    assert r.status_code == 201, r.text
    assert r.json()["customer_id"] == cid and r.json()["customer_name"] == "경비거래처"
    # 거래처별 필터
    r = client.get("/api/v1/expenses", headers=h, params={"customer_id": cid}).json()
    assert r["total"] == 1
    # 경비 참조 있는 거래처 삭제 보호
    r = client.delete(f"/api/v1/customers/{cid}", headers=h)
    assert r.status_code == 409
    # 다른 워크스페이스 거래처 참조 차단
    ws2 = _ws(client, token, name="다른기업")
    cid2 = client.post("/api/v1/customers", headers=_h(token, ws2), json={"name": "타사거래처"}).json()["id"]
    r = client.post("/api/v1/expenses", headers=h, json={
        "category_id": cats[0]["id"], "expense_date": "2026-12-01", "amount": "1000",
        "customer_id": cid2})
    assert r.status_code == 422
