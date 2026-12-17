"""Final-project 경영 분석 연동 — 읽기 전용 데이터 조회 API (/api/erp/v1).

계약서: docs/ERP_INTEGRATION_PACKAGE/ERP_API_CONTRACT.md
- 서버 간 Bearer 토큰 인증(환경변수 ERP_INTEGRATION_TOKEN) + company_id=워크스페이스 ID
- 스냅샷: 인메모리 불변 캐시(단일 프로세스 로컬 개발 기준, TTL 10분, 만료 시 409)
- 미지원 데이터는 생성하지 않고 status로 명시한다.
"""
import hashlib
import json
import os
import time
import uuid
from datetime import date, datetime, timedelta

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.db.session import SessionLocal
from app.db.models.core.audit_log import AuditLog
from app.db.models.integration import IntegrationClient, IntegrationSnapshot, utcnow_naive

router = APIRouter(prefix="/api/erp/v1", tags=["integration"])

SNAPSHOT_TTL_SEC = 600

# 데이터셋 → 영역·지원 상태·날짜 기준 정의
# status: available / partial / unsupported / error
DATASETS = {
    # orders 영역
    "products": {"area": "orders", "status": "available", "date_basis": "snapshot", "priority": "P2"},
    "customers": {"area": "orders", "status": "available", "date_basis": "snapshot", "priority": "P2"},
    "orders": {"area": "orders", "status": "available", "date_basis": "confirmation_date", "priority": "P0",
               "note": "우리 ERP는 주문/확정 통합 구조 — 확정일=issue_date, 견적=quotation. total_amount는 부가세 포함, 라인 금액은 공급가 기준"},
    "order_lines": {"area": "orders", "status": "available", "date_basis": "parent_order", "priority": "P0",
                    "note": "출고는 주문 단위 — 출고 시 전 라인 전량 납품으로 remaining/delivered를 실제 상태로 제공"},
    "deliveries": {"area": "orders", "status": "available", "date_basis": "delivery_date", "priority": "P0",
                   "note": "주문 단위 출고를 라인별로 전개 — delivered_qty=ordered_qty(전량 출고 구조)"},
    # purchasing 영역
    "suppliers": {"area": "purchasing_inventory_bom", "status": "available", "date_basis": "snapshot", "priority": "P0"},
    "materials": {"area": "purchasing_inventory_bom", "status": "partial", "date_basis": "snapshot", "priority": "P0",
                  "note": "자재/상품 구분 없음 — material_id는 상품 ID로 대체(partial)"},
    "inventory": {"area": "purchasing_inventory_bom", "status": "available", "date_basis": "snapshot", "priority": "P0",
                  "note": "예약 재고 개념이 없는 ERP라 reserved_qty=0이 실제 값 — material_id는 상품 ID"},
    "bom": {"area": "purchasing_inventory_bom", "status": "unsupported", "date_basis": "snapshot", "priority": "P0"},
    "purchase_orders": {"area": "purchasing_inventory_bom", "status": "partial", "date_basis": "order_date", "priority": "P0",
                        "note": "헤더+라인 목록 제공 — 다중 자재 발주는 lines로 표시"},
    "receipts": {"area": "purchasing_inventory_bom", "status": "available", "date_basis": "received_date", "priority": "P0",
                 "note": "실제 입고는 라인 전개로 수량 제공 — expected는 발주 잔량 기반 예정으로 상태 구분"},
    "inventory_opening": {"area": "purchasing_inventory_bom", "status": "unsupported", "date_basis": "as_of", "priority": "P1"},
    "inventory_movements": {"area": "purchasing_inventory_bom", "status": "available", "date_basis": "date", "priority": "P2"},
    # production 영역 — 전부 미지원
    "production_material_requirements": {"area": "production_quality_delivery", "status": "unsupported", "date_basis": "week_start", "priority": "P0"},
    "production_history": {"area": "production_quality_delivery", "status": "unsupported", "date_basis": "period", "priority": "P0"},
    "production_plans": {"area": "production_quality_delivery", "status": "unsupported", "date_basis": "week_start", "priority": "P0"},
    "work_orders": {"area": "production_quality_delivery", "status": "unsupported", "date_basis": "period", "priority": "P2"},
    "quality_records": {"area": "production_quality_delivery", "status": "unsupported", "date_basis": "period", "priority": "P1"},
    "equipment_utilization": {"area": "production_quality_delivery", "status": "unsupported", "date_basis": "period", "priority": "P0"},
    # cash_flow 영역
    "cash_accounts": {"area": "cash_flow", "status": "unsupported", "date_basis": "snapshot", "priority": "P0",
                      "note": "기업 현금 계좌 원장 없음(B2C 개인 계좌는 개인 데이터라 미포함)"},
    "cash_flow_events": {"area": "cash_flow", "status": "partial", "date_basis": "date", "priority": "P0",
                         "note": "실제 수금·비용 지출만 부분 제공 — 계좌/예정 현금 원장은 미지원"},
    "scheduled_obligations": {"area": "cash_flow", "status": "unsupported", "date_basis": "due_date", "priority": "P1"},
    "balance_sheet_supplement": {"area": "cash_flow", "status": "unsupported", "date_basis": "snapshot", "priority": "P1"},
    "income_statement_supplement": {"area": "cash_flow", "status": "unsupported", "date_basis": "period", "priority": "P1"},
    # lending 영역
    "loan_contracts": {"area": "lending_receivables_payables", "status": "unsupported", "date_basis": "snapshot", "priority": "P0"},
    "debt_schedules": {"area": "lending_receivables_payables", "status": "unsupported", "date_basis": "due_date", "priority": "P0"},
    "receivables": {"area": "lending_receivables_payables", "status": "available", "date_basis": "snapshot", "priority": "P0"},
    "payables": {"area": "lending_receivables_payables", "status": "partial", "date_basis": "snapshot", "priority": "P0",
                 "note": "매입 지급 추적 없음 — remaining_amount=total_amount(미지급 가정, 상한 추정)"},
    "foreign_exposures": {"area": "lending_receivables_payables", "status": "unsupported", "date_basis": "snapshot", "priority": "P0"},
    # workforce 영역 — 전부 미지원
    "departments": {"area": "workforce_equipment", "status": "unsupported", "date_basis": "snapshot", "priority": "P2"},
    "labor_summaries": {"area": "workforce_equipment", "status": "unsupported", "date_basis": "period", "priority": "P2"},
    "capex_plans": {"area": "workforce_equipment", "status": "unsupported", "date_basis": "planned_date", "priority": "P2"},
}


def _db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def _token_hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _err(status: int, code: str, message: str):
    raise HTTPException(status, detail={"error": {"code": code, "message": message}, "request_id": str(uuid.uuid4())})


def _parse_allowed_ids(raw: str) -> list[int]:
    return [int(part.strip()) for part in raw.split(",") if part.strip().isdigit()]


def _legacy_client(db: Session, token: str) -> IntegrationClient | None:
    """기존 단일 토큰의 안전한 개발 전환. 운영 환경에서는 자동 생성하지 않는다."""
    if get_settings().app_env.lower() == "production":
        return None
    expected = get_settings().erp_integration_token
    if not expected or token != expected:
        return None
    token_hash = _token_hash(token)
    client = db.query(IntegrationClient).filter_by(name="legacy-env-token").first()
    allowed = _parse_allowed_ids(get_settings().erp_integration_allowed_company_ids)
    rate_limit = get_settings().erp_integration_rate_limit_per_minute
    if client is None:
        client = IntegrationClient(
            name="legacy-env-token",
            token_hash=token_hash,
            allowed_workspace_ids=allowed,
            rate_limit_per_minute=rate_limit,
        )
        db.add(client)
    else:
        # 개발용 환경 토큰 전환 레코드는 하나만 유지하고 현재 설정값으로 갱신한다.
        client.token_hash = token_hash
        client.allowed_workspace_ids = allowed
        client.rate_limit_per_minute = rate_limit
    db.flush()
    return client


def _increment_rate_window(db: Session, client_id: int, minute: int) -> int:
    """분 단위 카운터를 DB에서 원자적으로 증가시켜 현재 값을 반환한다.

    sqlite는 ON CONFLICT, mysql/tidb는 ON DUPLICATE KEY UPDATE upsert를 사용해
    다중 워커/프로세스에서도 카운트가 합산된다.
    """
    from sqlalchemy import text
    dialect = db.get_bind().dialect.name
    if dialect == "sqlite":
        db.execute(text(
            "INSERT INTO integration_rate_windows (client_id, window_minute, count) VALUES (:c, :m, 1) "
            "ON CONFLICT(client_id, window_minute) DO UPDATE SET count = integration_rate_windows.count + 1"
        ), {"c": client_id, "m": minute})
    else:
        db.execute(text(
            "INSERT INTO integration_rate_windows (client_id, window_minute, count) VALUES (:c, :m, 1) "
            "ON DUPLICATE KEY UPDATE count = count + 1"
        ), {"c": client_id, "m": minute})
    count = db.execute(text(
        "SELECT count FROM integration_rate_windows WHERE client_id = :c AND window_minute = :m"
    ), {"c": client_id, "m": minute}).scalar() or 1
    if count == 1:
        # 해당 분의 첫 요청일 때만 이전 윈도우를 정리해 테이블이 무한히 커지지 않게 한다.
        db.execute(text("DELETE FROM integration_rate_windows WHERE window_minute < :m"), {"m": minute - 2})
    return int(count)


def _auth(authorization: str = Header(default=""), db: Session = Depends(_db)):
    if not authorization.startswith("Bearer "):
        _err(401, "unauthorized", "인증 실패")
    token = authorization[7:]
    client = db.query(IntegrationClient).filter_by(token_hash=_token_hash(token)).first() or _legacy_client(db, token)
    now = utcnow_naive()
    if client is None or client.revoked_at is not None or (client.expires_at is not None and client.expires_at <= now):
        _err(401, "unauthorized", "인증 실패 또는 만료·폐기된 토큰")
    minute = int(time.time() // 60)
    count = _increment_rate_window(db, client.id, minute)
    if count > client.rate_limit_per_minute:
        _err(429, "rate_limited", "요청 제한 초과")
    client.last_used_at = now
    db.commit()
    return client


def _audit(db: Session, client: IntegrationClient, company_id: str | int | None, action: str, result: str, detail: dict | None = None):
    try:
        ws_id = int(company_id) if company_id is not None and str(company_id).isdigit() else None
        db.add(AuditLog(workspace_id=ws_id, user_id=None, action="integration_api_access", entity_type="integration_client", entity_id=str(client.id),
                        summary={"client_name": client.name, "api_action": action, "result": result, **(detail or {})}))
        db.commit()
    except Exception:
        db.rollback()


def _check_company(db: Session, company_id: str, client: IntegrationClient):
    from sqlalchemy import text
    row = db.execute(text("SELECT id, type FROM workspaces WHERE id = :i AND deleted_at IS NULL"), {"i": company_id}).first()
    if not row:
        _err(404, "company_not_found", "없는 기업")
    if row[1] not in ("COMPANY", "SOLE_PROPRIETOR"):
        _err(403, "company_type_unsupported", "기업형 워크스페이스만 연동 가능")
    allowed = {int(x) for x in (client.allowed_workspace_ids or [])}
    if int(company_id) not in allowed:
        _err(403, "company_forbidden", "이 연동 토큰에 허용되지 않은 기업")
    return row[1]


def _d(v):
    if v is None:
        return None
    if isinstance(v, datetime):
        return v.date().isoformat()
    if isinstance(v, date):
        return v.isoformat()
    return str(v)[:10]


def _num(v):
    if v is None:
        return None
    # 입고 items JSON 등에서 수량이 문자열('90.000')로 역직렬화되는 경우가 있어 float 경유로 정규화
    f = float(v)
    return int(f) if f == int(f) else f


def build_rows(db: Session, ws: str) -> dict:
    """워크스페이스 전체 영역 행을 한 번에 수집 — 스냅샷 불변성 확보용."""
    from sqlalchemy import text
    q = lambda sql, **kw: db.execute(text(sql), {"ws": ws, **kw}).fetchall()
    rows = {k: [] for k in DATASETS}

    for r in q("SELECT id,sku,name,unit,price,cost,safety_stock,is_active FROM products WHERE workspace_id=:ws AND deleted_at IS NULL ORDER BY id"):
        rows["products"].append({"product_id": str(r[0]), "sku": r[1], "product_name": r[2], "unit": r[3] or "개",
                                 "unit_price": _num(r[4]), "cost_krw": _num(r[5]), "safety_stock_qty": _num(r[6]) or 0, "is_active": bool(r[7])})
        # materials — 상품을 자재로 부분 대체(partial 명시)
        rows["materials"].append({"material_id": str(r[0]), "material_name": r[2], "unit": r[3] or "개", "is_active": bool(r[7])})

    for r in q("SELECT id,name,type,biz_no,ceo,email,phone,relation FROM customers WHERE workspace_id=:ws AND deleted_at IS NULL AND is_active=1 ORDER BY id"):
        rel = (r[7] or "").lower()
        base = {"name": r[1], "biz_no": r[3], "ceo": r[4], "email": r[5], "phone": r[6]}
        if rel in ("customer", "both", "매출", "") or "customer" in rel or "매출" in rel:
            rows["customers"].append({"customer_id": str(r[0]), "customer_name": r[1], "biz_no": r[3], "ceo": r[4], "email": r[5], "phone": r[6]})
        if rel in ("supplier", "vendor", "both", "매입", "") or "supplier" in rel or "매입" in rel:
            rows["suppliers"].append({"supplier_id": str(r[0]), "supplier_name": r[1], "biz_no": r[3], "ceo": r[4], "email": r[5], "phone": r[6]})

    sale_status_map = {"quote": "quotation", "issued": "confirmed", "partially_paid": "confirmed", "paid": "completed", "cancelled": "cancelled"}
    sales = q("SELECT id,customer_id,doc_no,issue_date,due_date,status,total_amount,currency,paid_amount,receivable_amount,shipped_at,supply_amount,tax_amount FROM sales WHERE workspace_id=:ws AND deleted_at IS NULL ORDER BY id")
    sale_customer = {str(r[0]): r[1] for r in sales}
    sale_shipped = {str(r[0]): r[10] for r in sales}  # order 단위 출고일 — None이면 미출고
    customer_names = {str(r[0]): r[1] for r in q("SELECT id,name FROM customers WHERE workspace_id=:ws AND deleted_at IS NULL")}
    product_units = {str(r[0]): (r[1] or "개") for r in q("SELECT id,unit FROM products WHERE workspace_id=:ws AND deleted_at IS NULL")}
    for r in sales:
        sid, status = str(r[0]), r[5]
        if status == "cancelled":
            continue  # 취소 제외(계약 4항)
        confirmed = status in ("issued", "partially_paid", "paid")
        rows["orders"].append({
            "order_id": sid, "customer_id": str(r[1]) if r[1] else None,
            "customer_name": customer_names.get(str(r[1]) or ""),
            "doc_no": r[2],
            "confirmation_date": _d(r[3]) if confirmed else None, "confirmed": confirmed,
            "currency": r[7] or "KRW", "status": sale_status_map.get(status, status),
            "total_amount": _num(r[6]), "supply_amount": _num(r[11]), "tax_amount": _num(r[12]),
            "order_date": _d(r[3]), "promised_delivery_date": _d(r[4]),
            "scenario_status": "historical" if confirmed else "planned"})
    for r in q("SELECT id,sale_id,product_id,description,qty,unit_price,amount FROM sales_items WHERE deleted_at IS NULL ORDER BY id"):
        sale_id = str(r[1])
        if sale_id not in sale_customer:
            continue  # 타 워크스페이스 라인 제외(부모 기준)
        shipped_at = sale_shipped.get(sale_id)
        ordered = _num(r[4])
        # 출고는 주문 단위로만 존재 — 출고된 주문은 전 라인 전량 납품이 실제 상태다.
        delivered = ordered if shipped_at else 0
        rows["order_lines"].append({
            "order_line_id": str(r[0]), "order_id": sale_id, "product_id": str(r[2]) if r[2] else None,
            "product_name": r[3], "ordered_qty": ordered, "remaining_qty": (ordered or 0) - (delivered or 0),
            "delivered_qty": delivered,
            "unit_price": _num(r[5]), "line_amount": _num(r[6]), "currency": "KRW",
            "unit": product_units.get(str(r[2]) or "", "개")})
        if shipped_at:
            rows["deliveries"].append({
                "delivery_id": sale_id + "-" + str(r[0]), "order_id": sale_id, "order_line_id": str(r[0]),
                "delivery_date": _d(shipped_at), "delivered_qty": delivered,
                "status": "delivered", "note": "주문 단위 출고를 라인으로 전개"})

    purchase_info = {}
    purchase_rows = q("SELECT id,customer_id,doc_no,order_date,status,total_amount,currency,expected_date FROM purchases WHERE workspace_id=:ws AND deleted_at IS NULL ORDER BY id")
    for r in purchase_rows:
        pid, status = str(r[0]), r[4]
        if status == "cancelled":
            continue
        purchase_info[pid] = {"supplier_id": str(r[1]) if r[1] else None, "doc_no": r[2], "order_date": _d(r[3]),
                              "status": status, "total_amount": r[5], "currency": r[6] or "KRW", "expected_date": _d(r[7])}
        # payables — 지급 추적 없어 전액 미지급 상한(partial)
        if status in ("ordered", "partially_received", "received"):
            rows["payables"].append({
                "bill_id": "po-" + pid, "supplier_id": str(r[1]) if r[1] else None,
                "confirmed": status != "ordered", "currency": r[6] or "KRW",
                "remaining_amount": _num(r[5]), "status": "open",
                "due_date": _d(r[7]), "invoice_date": _d(r[3]),
                "note": "지급 추적 없음 — remaining은 상한 추정"})

    # 발주 라인 수집 — 헤더에 lines로 붙여 다중 자재 발주도 유실하지 않는다.
    lines_by_po: dict = {}
    purchase_line_map: dict = {}
    for r in q("""SELECT pi.id,pi.purchase_id,pi.product_id,pi.description,pi.qty,pi.unit_price,pi.amount,pi.received_qty,p.unit
                  FROM purchase_items pi
                  JOIN purchases pu ON pu.id=pi.purchase_id AND pu.deleted_at IS NULL
                  LEFT JOIN products p ON p.id=pi.product_id
                  WHERE pi.deleted_at IS NULL AND pu.workspace_id=:ws ORDER BY pi.id"""):
        po_id = str(r[1])
        if po_id not in purchase_info:
            continue
        item = {"purchase_item_id": str(r[0]), "material_id": str(r[2]) if r[2] else None,
                "material_name": r[3], "ordered_qty": _num(r[4]), "received_qty": _num(r[7]) or 0,
                "unit_price": _num(r[5]), "amount": _num(r[6]), "unit": r[8] or "개"}
        lines_by_po.setdefault(po_id, []).append(item)
        purchase_line_map[str(r[0])] = (po_id, item)

    for pid, info in purchase_info.items():
        po_status = {"draft": "planned", "ordered": "confirmed", "partially_received": "confirmed", "received": "received"}.get(info["status"], info["status"])
        lines = lines_by_po.get(pid, [])
        first = lines[0] if lines else {}
        rows["purchase_orders"].append({
            "purchase_order_id": pid, "supplier_id": info["supplier_id"], "doc_no": info["doc_no"],
            "order_date": info["order_date"], "status": po_status, "currency": info["currency"],
            "amount_krw": _num(info["total_amount"]), "amount_contract_currency": _num(info["total_amount"]),
            "expected_receipt_date": info["expected_date"],
            "material_id": first.get("material_id"), "ordered_qty": first.get("ordered_qty"), "unit": first.get("unit"),
            "unit_price": first.get("unit_price"), "lines": lines,
            "forecast_cash_included": False, "scenario_status": "historical" if info["status"] == "received" else "confirmed_future",
            "note": "헤더+라인 목록 — 다중 자재는 lines 참조"})
        # 미입고 잔량은 expected 입고로 표현(기존 발주 데이터의 표현이며 신규 업무 데이터 생성 아님)
        for item in lines:
            remaining = (item.get("ordered_qty") or 0) - (item.get("received_qty") or 0)
            if info["status"] in ("ordered", "partially_received") and remaining > 0:
                rows["receipts"].append({
                    "receipt_id": "expected-" + item["purchase_item_id"], "purchase_order_id": pid,
                    "material_id": item["material_id"], "expected_date": info["expected_date"],
                    "expected_qty": _num(remaining), "status": "expected", "unit": item["unit"],
                    "note": "발주 잔량 기반 예정 입고"})

    # 실제 입고의 items JSON을 라인으로 전개해 material_id/received_qty를 채운다.
    for r in q("SELECT id,purchase_id,received_date,items FROM purchase_receipts WHERE workspace_id=:ws AND deleted_at IS NULL ORDER BY id"):
        rid, po_id = str(r[0]), str(r[1])
        try:
            receipt_items = json.loads(r[3] or "[]")
        except Exception:
            receipt_items = []
        emitted = False
        for entry in receipt_items if isinstance(receipt_items, list) else []:
            line_key = str(entry.get("purchase_item_id") or "")
            po_line = purchase_line_map.get(line_key)
            if not po_line:
                continue
            parent_po, line = po_line
            rows["receipts"].append({
                "receipt_id": rid + "-" + line_key, "purchase_order_id": parent_po,
                "material_id": line["material_id"], "received_date": _d(r[2]),
                "received_qty": _num(entry.get("qty")), "status": "received", "unit": line["unit"],
                "note": "입고 라인"})
            emitted = True
        if not emitted:
            rows["receipts"].append({
                "receipt_id": rid, "purchase_order_id": po_id, "material_id": None,
                "received_date": _d(r[2]), "received_qty": None, "status": "received", "unit": None,
                "note": "입고 헤더 — 라인 매핑 불가"})

    for r in q("SELECT product_id,quantity,location FROM inventory WHERE workspace_id=:ws AND deleted_at IS NULL ORDER BY product_id"):
        ss = db.execute(text("SELECT safety_stock FROM products WHERE id=:p"), {"p": r[0]}).scalar()
        rows["inventory"].append({
            "material_id": str(r[0]), "as_of": date.today().isoformat(),
            "on_hand_qty": _num(r[1]) or 0, "reserved_qty": 0,
            "available_qty": _num(r[1]) or 0, "safety_stock_qty": _num(ss) or 0,
            "unit": product_units.get(str(r[0]), "개"), "location": r[2]})
    for r in q("SELECT id,product_id,movement_type,qty,ref_type,ref_id,moved_at FROM inventory_movements WHERE workspace_id=:ws AND deleted_at IS NULL ORDER BY moved_at,id"):
        rows["inventory_movements"].append({
            "movement_id": str(r[0]), "material_id": str(r[1]), "movement_type": r[2],
            "qty": _num(r[3]), "ref_type": r[4], "ref_id": str(r[5]) if r[5] else None, "date": _d(r[6])})

    for r in q("SELECT id,customer_id,doc_no,issue_date,due_date,status,total_amount,currency,receivable_amount FROM sales WHERE workspace_id=:ws AND deleted_at IS NULL AND receivable_amount>0 ORDER BY id"):
        if r[5] in ("issued", "partially_paid"):
            rows["receivables"].append({
                "invoice_id": str(r[0]), "customer_id": str(r[1]) if r[1] else None, "doc_no": r[2],
                "confirmed": True, "currency": r[7] or "KRW", "remaining_amount": _num(r[8]),
                "status": "open", "invoice_date": _d(r[3]), "due_date": _d(r[4])})

    # 현금 이벤트는 확인 가능한 실제 수금·비용 지출만 제공한다. 예정 원장/계좌 데이터는 없으므로 생성하지 않는다.
    for r in q("""SELECT sp.id,sp.sale_id,sp.paid_date,sp.amount,sp.method,s.currency
                  FROM sales_payments sp JOIN sales s ON s.id=sp.sale_id AND s.deleted_at IS NULL
                  WHERE sp.workspace_id=:ws AND sp.deleted_at IS NULL ORDER BY sp.paid_date,sp.id"""):
        amount = _num(r[3])
        rows["cash_flow_events"].append({
            "cash_event_id": "sp-" + str(r[0]), "aggregation_key": "receivable:" + str(r[1]) + ":payment:" + str(r[0]),
            "amount_krw": amount, "amount": amount, "currency": r[5] or "KRW",
            "date": _d(r[2]), "direction": "inflow", "source_type": "receivable", "source_id": str(r[1]),
            "confirmed": True, "forecast_included": False, "scenario_status": "historical",
            "transaction_type": "receivable_collection", "note": "수금(" + str(r[4] or "method-unknown") + ")"})
    for r in q("SELECT id,expense_date,amount,currency,payee,payment_method FROM expenses WHERE workspace_id=:ws AND deleted_at IS NULL ORDER BY expense_date,id"):
        amount = _num(r[2])
        rows["cash_flow_events"].append({
            "cash_event_id": "exp-" + str(r[0]), "aggregation_key": "expense:" + str(r[0]),
            "amount_krw": amount, "amount": amount, "currency": r[3] or "KRW",
            "date": _d(r[1]), "direction": "outflow", "source_type": "obligation", "source_id": str(r[0]),
            "confirmed": True, "forecast_included": False, "scenario_status": "historical",
            "transaction_type": "operating_payment", "note": "비용 지출(" + str(r[4] or r[5] or "payee-unknown") + ")"})
    return rows


def _make_meta(ws: str, snapshot: dict | None = None) -> dict:
    return {
        "schema_version": "1.0", "company_id": ws, "source": "erp", "generated_data": True,
        "note": "현재 DB는 개발용 가상 데이터 — generated_data=true",
    }


@router.get("/capabilities")
def capabilities(company_id: str = Query(...), client: IntegrationClient = Depends(_auth), db: Session = Depends(_db)):
    _check_company(db, company_id, client)
    _audit(db, client, company_id, "capabilities", "success")
    return {
        **_make_meta(company_id),
        "snapshot_supported": True,
        "snapshot_scope": "persistent database snapshot, TTL 600s — latest-only, no historical reconstruction",
        "latest_as_of": date.today().isoformat(),
        "datasets": {k: {"status": v["status"], "area": v["area"], "priority": v["priority"],
                         "date_basis": v["date_basis"], **({"note": v["note"]} if "note" in v else {})}
                     for k, v in DATASETS.items()},
    }


@router.get("/snapshots/latest")
def latest_snapshot(company_id: str = Query(...), as_of: str | None = Query(default=None),
                    client: IntegrationClient = Depends(_auth), db: Session = Depends(_db)):
    _check_company(db, company_id, client)
    today = date.today().isoformat()
    if as_of and as_of != today:
        raise HTTPException(404, detail={"error": {"code": "as_of_not_supported", "message": "과거 기준일 스냅샷 미지원 — 최신 기준일만 제공"}, "request_id": str(uuid.uuid4())})
    rows = build_rows(db, company_id)
    sid = "snap-" + uuid.uuid4().hex[:24]
    now = utcnow_naive()
    expires = now + timedelta(seconds=SNAPSHOT_TTL_SEC)
    snapshot = IntegrationSnapshot(snapshot_id=sid, client_id=client.id, workspace_id=int(company_id),
                                   as_of_date=today, rows_json=rows, created_at=now, expires_at=expires)
    db.add(snapshot)
    db.query(IntegrationSnapshot).filter(IntegrationSnapshot.expires_at < now - timedelta(days=1)).delete()
    db.commit()
    _audit(db, client, company_id, "snapshots_latest", "success", {"snapshot_id": sid})
    return {
        **_make_meta(company_id),
        "snapshot_id": sid, "as_of_date": today, "version": 1,
        "observed_from": None, "observed_to": today,
        "forecast_from": None, "forecast_to": None,
        "generated_at": datetime.now().astimezone().isoformat(),
    }


@router.get("/areas/{area_key}")
def get_area(area_key: str, company_id: str = Query(...), snapshot_id: str = Query(...),
             start_date: str | None = Query(default=None), end_date: str | None = Query(default=None),
             limit: int = Query(default=100, ge=1, le=500), offset: int = Query(default=0, ge=0),
             client: IntegrationClient = Depends(_auth), db: Session = Depends(_db)):
    valid_areas = {v["area"] for v in DATASETS.values()}
    if area_key not in valid_areas:
        raise HTTPException(404, detail={"error": {"code": "area_not_found", "message": "없는 영역"}, "request_id": str(uuid.uuid4())})
    _check_company(db, company_id, client)
    snap = db.query(IntegrationSnapshot).filter_by(snapshot_id=snapshot_id).first()
    if not snap:
        _err(404, "snapshot_not_found", "없는 스냅샷 — snapshots/latest부터 시작")
    now = utcnow_naive()
    if snap.expires_at <= now:
        _audit(db, client, company_id, "area", "snapshot_expired", {"snapshot_id": snapshot_id, "area": area_key})
        _err(409, "snapshot_expired", "스냅샷 만료 — 처음부터 다시 조회")
    if snap.workspace_id != int(company_id) or snap.client_id != client.id:
        _audit(db, client, company_id, "area", "forbidden", {"snapshot_id": snapshot_id, "area": area_key})
        _err(403, "snapshot_forbidden", "이 토큰 또는 기업의 스냅샷이 아님")
    snap_rows = snap.rows_json
    snap_as_of = snap.as_of_date

    records = []
    dataset_meta = {}
    for ds_key, spec in DATASETS.items():
        if spec["area"] != area_key:
            continue
        all_rows = snap_rows.get(ds_key) or []
        if spec["status"] == "unsupported":
            dataset_meta[ds_key] = {"status": "unsupported", "total_filtered": None,
                                    "date_basis": spec["date_basis"], **({"note": spec["note"]} if "note" in spec else {})}
            continue
        # 날짜 필터 — 날짜 없는 마스터·스냅샷 행은 보존(계약 3항)
        filtered = all_rows
        basis = spec["date_basis"]
        if start_date or end_date:
            def in_range(row):
                dv = row.get(basis) or row.get("date") or row.get("order_date")
                if not dv:
                    return True  # 날짜 없는 행 보존
                if start_date and dv < start_date:
                    return False
                if end_date and dv > end_date:
                    return False
                return True
            filtered = [r for r in all_rows if in_range(r)]
        dataset_meta[ds_key] = {"status": spec["status"], "total_filtered": len(filtered),
                                "unit": "mixed", "currency": "KRW",
                                "date_basis": basis, **({"note": spec["note"]} if "note" in spec else {})}
        for row in filtered:
            records.append({"dataset_id": ds_key, **row})

    total = len(records)
    page = records[offset:offset + limit]
    next_offset = offset + limit if offset + limit < total else None
    _audit(db, client, company_id, "area", "success", {"snapshot_id": snapshot_id, "area": area_key, "offset": offset, "limit": limit})
    return {
        "area_key": area_key,
        "records": page,
        "pagination": {"offset": offset, "limit": limit, "total_filtered": total,
                       "has_more": next_offset is not None, "next_offset": next_offset},
        "metadata": {**_make_meta(company_id), "snapshot_id": snapshot_id,
                     "as_of_date": snap_as_of, "datasets": dataset_meta},
    }
