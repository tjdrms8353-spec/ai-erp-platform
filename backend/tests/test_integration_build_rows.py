"""build_rows 회귀 — 운영 500의 실제 원인(입고 JSON 문자열 수량) 재현.

purchase_receipts.items JSON에는 qty가 Decimal 직렬화 결과인 문자열('90.000')로
저장될 수 있다. _num이 문자열을 int()로 직접 변환해 ValueError가 발생하던 결함의 회귀.
"""
import json
from datetime import date

from app.api.v1.integration import build_rows, _num
from app.db.models.core import User, Workspace, Membership
from app.db.models.b2b.customer import Customer
from app.db.models.b2b.product import Product
from app.db.models.b2b.purchase import Purchase, PurchaseItem, PurchaseReceipt
from app.core.security import hash_password


def test_num_handles_numeric_strings():
    assert _num("90.000") == 90
    assert _num("90.5") == 90.5
    assert _num(90) == 90
    assert _num(None) is None
    from decimal import Decimal
    assert _num(Decimal("12.00")) == 12


def _seed_purchase_with_string_qty_receipt(db):
    u = User(email="br@test.com", password_hash=hash_password("x"), display_name="t", status="ACTIVE")
    db.add(u); db.flush()
    ws = Workspace(name="br ws", type="COMPANY", owner_id=u.id)
    db.add(ws); db.flush()
    db.add(Membership(workspace_id=ws.id, user_id=u.id, role="owner"))
    c = Customer(workspace_id=ws.id, name="공급처", type="corp", relation="supplier", is_active=True)
    db.add(c); db.flush()
    p = Product(workspace_id=ws.id, sku="P1", name="상품", price=100, track_inventory=True)
    db.add(p); db.flush()
    po = Purchase(workspace_id=ws.id, customer_id=c.id, doc_no="PO-1", order_date=date.today(),
                  status="partially_received", total_amount=9000, currency="KRW")
    db.add(po); db.flush()
    pi = PurchaseItem(purchase_id=po.id, product_id=p.id, description="상품",
                      qty=100, unit_price=90, amount=9000, received_qty=90)
    db.add(pi); db.flush()
    # 운영 실제 형태 재현 — qty가 문자열로 직렬화된 입고 JSON
    rc = PurchaseReceipt(workspace_id=ws.id, purchase_id=po.id, received_date=date.today(),
                         items=[{"purchase_item_id": pi.id, "qty": "90.000"}])
    db.add(rc); db.commit()
    return ws


def test_build_rows_with_string_qty_receipt(db_session):
    ws = _seed_purchase_with_string_qty_receipt(db_session)
    rows = build_rows(db_session, str(ws.id))
    # 500 없이 수집되고 문자열 수량이 숫자로 정규화
    received = [r for r in rows["receipts"] if r.get("status") == "received" and r.get("received_qty") is not None]
    assert received, "입고 라인이 수집되어야 함"
    assert received[0]["received_qty"] == 90  # '90.000' → 90
    json.dumps(rows)  # 스냅샷 저장 직렬화 가능


def _seed_sales(db, shipped):
    """출고/미출고 매출 1건씩 — 라인 잔량·납품 전개 검증용."""
    from app.db.models.b2b.sale import Sale, SaleItem
    u = User(email="br2@test.com", password_hash=hash_password("x"), display_name="t", status="ACTIVE")
    db.add(u); db.flush()
    ws = Workspace(name="br ws2", type="COMPANY", owner_id=u.id)
    db.add(ws); db.flush()
    db.add(Membership(workspace_id=ws.id, user_id=u.id, role="owner"))
    c = Customer(workspace_id=ws.id, name="거래처", type="corp", relation="customer", is_active=True)
    db.add(c); db.flush()
    p = Product(workspace_id=ws.id, sku="P9", name="반도체", unit="EA", price=1000, track_inventory=True)
    db.add(p); db.flush()
    from datetime import datetime
    for i, ship in enumerate(shipped):
        s = Sale(workspace_id=ws.id, customer_id=c.id, doc_no=f"S-{i}", issue_date=date.today(),
                 status="issued", supply_amount=100000, tax_amount=10000, total_amount=110000,
                 currency="KRW", shipped_at=datetime.utcnow() if ship else None)
        db.add(s); db.flush()
        db.add(SaleItem(sale_id=s.id, product_id=p.id, description="반도체", qty=100, unit_price=1000, amount=100000))
    db.commit()
    return ws


def test_order_lines_shipped_delivery_truth(db_session):
    """출고된 매출은 전 라인 전량 납품 — remaining=0·delivered=ordered, 라인별 납품 행 생성."""
    ws = _seed_sales(db_session, [True])
    rows = build_rows(db_session, str(ws.id))
    line = rows["order_lines"][0]
    assert line["remaining_qty"] == 0 and line["delivered_qty"] == 100 and line["ordered_qty"] == 100
    assert line["unit"] == "EA"  # 상품 단위 사용(하드코딩 '개' 아님)
    delivery = rows["deliveries"][0]
    assert delivery["order_line_id"] == line["order_line_id"]
    assert delivery["delivered_qty"] == 100 and delivery["delivery_date"]
    assert delivery["delivery_id"]


def test_order_lines_unshipped_remaining_truth(db_session):
    """미출고 매출은 전량 미납 — remaining=ordered·delivered=0, 납품 행 없음."""
    ws = _seed_sales(db_session, [False])
    rows = build_rows(db_session, str(ws.id))
    line = rows["order_lines"][0]
    assert line["remaining_qty"] == 100 and line["delivered_qty"] == 0
    assert rows["deliveries"] == []


def test_orders_amount_breakdown_and_customer_name(db_session):
    """orders는 부가세 분리 표기와 거래처명을 실제 값으로 제공."""
    ws = _seed_sales(db_session, [False])
    rows = build_rows(db_session, str(ws.id))
    order = rows["orders"][0]
    assert order["supply_amount"] == 100000 and order["tax_amount"] == 10000
    assert order["total_amount"] == 110000
    assert order["customer_name"] == "거래처"
    for field in ("confirmation_date", "confirmed", "currency", "order_id", "status", "total_amount"):
        assert field in order


def test_promoted_dataset_statuses():
    """승격 영역의 상태가 capabilities 정의에 반영됐는지 고정."""
    from app.api.v1.integration import DATASETS
    for key in ("orders", "order_lines", "deliveries", "inventory", "receipts"):
        assert DATASETS[key]["status"] == "available", key
    # 근거 없는 승격 방지 — 지급 추적·포장 단위·다중라인 헤더는 partial 유지
    for key in ("payables", "materials", "purchase_orders", "cash_flow_events"):
        assert DATASETS[key]["status"] == "partial", key
