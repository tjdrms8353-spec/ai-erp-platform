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
