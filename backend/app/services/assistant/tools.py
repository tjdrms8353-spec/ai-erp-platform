"""AI 업무 비서 read-only tool registry.

LLM이나 사용자가 SQL/테이블/함수 경로를 지정할 수 없고, 서버에 고정 등록된 도구만 실행한다.
모든 조회는 현재 인증 사용자의 workspace_id와 모듈/RBAC 권한을 통과해야 한다.
"""
import time
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable

from pydantic import BaseModel, ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError, ValidationAppError
from app.core.modules import modules_for_type
from app.core.rbac import role_at_least
from app.db.models.assistant import AssistantToolRun
from app.db.models.b2b import (
    Customer, Expense, ExpenseCategory, Inventory, InventoryMovement, Product,
    Purchase, PurchaseItem, PurchaseReceipt, Sale, SalePayment,
)
from app.db.models.b2c import (
    PersonalAccount, PersonalCategory, PersonalDocument, PersonalSchedule,
    PersonalTodo, PersonalTransaction,
)
from app.db.models.core import MemberRole, Membership, ModuleSetting, WorkspaceType
from app.db.models.review import ReviewJob
from app.db.models.core.mixins import _utcnow
from app.schemas.assistant import (
    AccountToolInput, CustomerToolInput, DocumentToolInput, ProductToolInput,
    ScheduleTodoInput, SearchToolInput, ToolInputBase, ToolResultEnvelope,
)

BUSINESS = [WorkspaceType.COMPANY.value, WorkspaceType.SOLE_PROPRIETOR.value]
PERSONAL = [WorkspaceType.PERSONAL.value]
ALL_WS = BUSINESS + PERSONAL


def _err(detail: str, code: str = "TOOL_ERROR", status: int = 422) -> AppError:
    return AppError(detail=detail, code=code, status_code=status)


def num(v) -> float:
    return float(v or 0)


def iso(v):
    return v.isoformat() if isinstance(v, (date, datetime)) else v


def norm(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (date, datetime)):
        return v.isoformat()
    if isinstance(v, list):
        return [norm(x) for x in v]
    if isinstance(v, dict):
        return {k: norm(x) for k, x in v.items()}
    return v


def rows_to_dicts(rows, fields):
    return [{k: norm(getattr(r, k)) for k in fields} for r in rows]


def apply_period(stmt, col, inp):
    if inp.from_date:
        stmt = stmt.where(col >= inp.from_date)
    if inp.to_date:
        stmt = stmt.where(col <= inp.to_date)
    return stmt


def pack(data, total, returned, basis, links=None):
    return data, total, returned, basis, links or []


def count_rows(db: Session, stmt) -> int:
    """limit/offset 적용 전 조건의 전체 건수."""
    return int(db.scalar(select(func.count()).select_from(stmt.order_by(None).subquery())) or 0)


def monthly_amounts(rows, date_key="date"):
    out = {}
    for r in rows:
        d = getattr(r, date_key)
        if not d:
            continue
        key = f"{d.year:04d}-{d.month:02d}"
        out.setdefault(key, {"month": key, "total_amount": 0.0, "count": 0})
        out[key]["total_amount"] += num(r.total_amount)
        out[key]["count"] += 1
    return sorted(out.values(), key=lambda x: x["month"])


@dataclass(frozen=True)
class ToolSpec:
    code: str
    name: str
    description: str
    workspace_types: list[str]
    module_code: str
    min_role: MemberRole
    input_model: type[BaseModel]
    handler: Callable
    max_rows: int = 100
    timeout_seconds: int = 10
    domain: str = "common"


def _sales(ctx, inp):
    ws = ctx.membership.workspace_id
    stmt = select(Sale).where(Sale.workspace_id == ws, Sale.deleted_at.is_(None))
    stmt = apply_period(stmt, Sale.issue_date, inp)
    rows = db_rows = ctx.db.scalars(stmt.order_by(Sale.issue_date.is_(None).asc(), Sale.issue_date.desc(), Sale.id.desc())).all()
    confirmed = [r for r in rows if r.status in ("issued", "partially_paid", "paid")]
    quotes = [r for r in rows if r.status == "quote"]
    cancelled = [r for r in rows if r.status == "cancelled"]
    by_status = {}
    for r in rows:
        by_status.setdefault(r.status, {"count": 0, "total_amount": 0.0})
        by_status[r.status]["count"] += 1
        by_status[r.status]["total_amount"] += num(r.total_amount)
    by_customer = {}
    for r in confirmed:
        name = r.customer.name if r.customer else f"거래처#{r.customer_id}"
        key = r.customer_id
        by_customer.setdefault(key, {"customer_id": r.customer_id, "customer_name": name, "total_amount": 0.0, "count": 0})
        by_customer[key]["total_amount"] += num(r.total_amount)
        by_customer[key]["count"] += 1
    data = {
        "quote": {"count": len(quotes), "total_amount": sum(num(r.total_amount) for r in quotes)},
        "confirmed_sales": {"count": len(confirmed), "total_amount": sum(num(r.total_amount) for r in confirmed)},
        "cancelled": {"count": len(cancelled), "total_amount": sum(num(r.total_amount) for r in cancelled)},
        "status_summary": by_status,
        "monthly_trend": monthly_amounts(confirmed, "issue_date"),
        "by_customer": sorted(by_customer.values(), key=lambda x: x["total_amount"], reverse=True)[:inp.limit],
        "sales": rows_to_dicts(rows[:inp.limit], ["id", "doc_no", "issue_date", "status", "total_amount", "paid_amount", "receivable_amount", "customer_id"]),
    }
    return pack(data, len(rows), min(len(rows), inp.limit), "매출 issue_date 기준. 취소 매출은 확정 매출에서 제외하고 별도 집계", [{"label": "매출 관리", "path": "/app/sales"}])


def _receivables(ctx, inp):
    ws = ctx.membership.workspace_id
    stmt = select(Sale).where(Sale.workspace_id == ws, Sale.deleted_at.is_(None), Sale.status != "cancelled")
    rows = ctx.db.scalars(stmt).all()
    open_rows = [r for r in rows if num(r.receivable_amount) > 0]
    by_customer = {}
    for r in open_rows:
        name = r.customer.name if r.customer else f"거래처#{r.customer_id}"
        x = by_customer.setdefault(r.customer_id, {"customer_id": r.customer_id, "customer_name": name, "receivable_amount": 0.0, "invoice_count": 0})
        x["receivable_amount"] += num(r.receivable_amount); x["invoice_count"] += 1
    pay_stmt = select(SalePayment).where(SalePayment.workspace_id == ws, SalePayment.deleted_at.is_(None))
    pay_stmt = apply_period(pay_stmt, SalePayment.paid_date, inp)
    payments = ctx.db.scalars(pay_stmt.order_by(SalePayment.paid_date.desc(), SalePayment.id.desc()).limit(inp.limit)).all()
    data = {
        "receivable_total": sum(num(r.receivable_amount) for r in open_rows),
        "open_invoice_count": len(open_rows),
        "partially_paid_count": sum(1 for r in rows if r.status == "partially_paid"),
        "by_customer": sorted(by_customer.values(), key=lambda x: x["receivable_amount"], reverse=True)[:inp.limit],
        "payments": rows_to_dicts(payments, ["id", "sale_id", "paid_date", "amount", "method", "memo"]),
    }
    return pack(data, len(open_rows), min(len(open_rows), inp.limit), "취소 제외 매출의 receivable_amount와 sales_payments.paid_date 기준", [{"label": "매출 관리", "path": "/app/sales"}])


def _purchase_overview(ctx, inp):
    ws = ctx.membership.workspace_id
    stmt = select(Purchase).where(Purchase.workspace_id == ws, Purchase.deleted_at.is_(None))
    stmt = apply_period(stmt, Purchase.order_date, inp)
    rows = ctx.db.scalars(stmt.order_by(Purchase.order_date.is_(None).asc(), Purchase.order_date.desc(), Purchase.id.desc())).all()
    by_status = {}
    by_supplier = {}
    for r in rows:
        by_status.setdefault(r.status, {"count": 0, "total_amount": 0.0})
        by_status[r.status]["count"] += 1; by_status[r.status]["total_amount"] += num(r.total_amount)
        if r.status != "cancelled":
            name = r.supplier.name if r.supplier else f"공급처#{r.customer_id}"
            x = by_supplier.setdefault(r.customer_id, {"customer_id": r.customer_id, "supplier_name": name, "total_amount": 0.0, "count": 0})
            x["total_amount"] += num(r.total_amount); x["count"] += 1
    data = {
        "draft": by_status.get("draft", {"count": 0, "total_amount": 0.0}),
        "ordered_or_received": {k: v for k, v in by_status.items() if k in ("ordered", "partially_received", "received")},
        "status_summary": by_status,
        "monthly_trend": monthly_amounts([r for r in rows if r.status != "cancelled"], "order_date"),
        "by_supplier": sorted(by_supplier.values(), key=lambda x: x["total_amount"], reverse=True)[:inp.limit],
        "purchases": rows_to_dicts(rows[:inp.limit], ["id", "doc_no", "order_date", "expected_date", "status", "total_amount", "customer_id"]),
    }
    return pack(data, len(rows), min(len(rows), inp.limit), "매입 order_date 기준. draft와 확정/입고 상태를 구분", [{"label": "매입 관리", "path": "/app/purchases"}])


def _receiving(ctx, inp):
    ws = ctx.membership.workspace_id
    stmt = select(PurchaseItem, Purchase).join(Purchase, PurchaseItem.purchase_id == Purchase.id).where(
        Purchase.workspace_id == ws, Purchase.deleted_at.is_(None), Purchase.status.in_(("ordered", "partially_received"))
    )
    pairs = ctx.db.execute(stmt).all()
    items = []
    for item, po in pairs:
        remaining = num(item.qty) - num(item.received_qty)
        if remaining > 0:
            items.append({"purchase_id": po.id, "doc_no": po.doc_no, "status": po.status, "purchase_item_id": item.id,
                          "product_id": item.product_id, "description": item.description, "ordered_qty": num(item.qty),
                          "received_qty": num(item.received_qty), "remaining_qty": remaining, "expected_date": iso(po.expected_date)})
    receipts = ctx.db.scalars(select(PurchaseReceipt).where(PurchaseReceipt.workspace_id == ws).order_by(PurchaseReceipt.received_date.desc()).limit(inp.limit)).all()
    data = {"unreceived_or_partial_items": items[:inp.limit], "recent_receipts": rows_to_dicts(receipts, ["id", "purchase_id", "received_date", "items", "memo"])}
    return pack(data, len(items), min(len(items), inp.limit), "ordered/partially_received 발주의 품목별 qty-received_qty 기준", [{"label": "매입 관리", "path": "/app/purchases"}])


def _product_inventory(ctx, inp):
    ws = ctx.membership.workspace_id
    if inp.product_id and not ctx.db.scalar(select(Product.id).where(Product.workspace_id == ws, Product.id == inp.product_id)):
        raise NotFoundError("상품을 찾을 수 없습니다")
    stmt = select(Product).where(Product.workspace_id == ws, Product.deleted_at.is_(None), Product.is_active.is_(True))
    if inp.query:
        stmt = stmt.where((Product.name.contains(inp.query)) | (Product.sku.contains(inp.query)))
    if inp.product_id:
        stmt = stmt.where(Product.id == inp.product_id)
    if inp.track_inventory is not None:
        stmt = stmt.where(Product.track_inventory.is_(inp.track_inventory))
    total = count_rows(ctx.db, stmt)
    products = ctx.db.scalars(stmt.order_by(Product.name).limit(inp.limit)).all()
    items = []
    low = []
    for p in products:
        invs = ctx.db.scalars(select(Inventory).where(Inventory.workspace_id == ws, Inventory.product_id == p.id)).all()
        qty = sum(num(i.quantity) for i in invs)
        row = {"product_id": p.id, "sku": p.sku, "name": p.name, "track_inventory": p.track_inventory,
               "unit": p.unit, "price": num(p.price), "safety_stock": p.safety_stock, "quantity": qty,
               "locations": rows_to_dicts(invs, ["id", "quantity", "location"])}
        items.append(row)
        threshold = inp.low_stock_threshold if inp.low_stock_threshold is not None else p.safety_stock
        if p.track_inventory and threshold is not None and qty <= threshold:
            low.append(row)
    data = {"products": items, "low_stock_candidates": low, "low_stock_basis": "사용자 입력 threshold 또는 상품 safety_stock. 임의 고정 기준 없음"}
    return pack(data, total, len(items), "활성 상품과 현재 inventory 합계. track_inventory=false는 서비스 상품으로 구분", [{"label": "상품/재고", "path": "/app/inventory"}])


def _movements(ctx, inp):
    ws = ctx.membership.workspace_id
    stmt = select(InventoryMovement).where(InventoryMovement.workspace_id == ws, InventoryMovement.deleted_at.is_(None))
    if inp.product_id:
        if not ctx.db.scalar(select(Product.id).where(Product.workspace_id == ws, Product.id == inp.product_id)):
            raise NotFoundError("상품을 찾을 수 없습니다")
        stmt = stmt.where(InventoryMovement.product_id == inp.product_id)
    total = count_rows(ctx.db, stmt)
    rows = ctx.db.scalars(stmt.order_by(InventoryMovement.moved_at.desc()).offset(inp.offset).limit(inp.limit)).all()
    data = {"movements": rows_to_dicts(rows, ["id", "product_id", "movement_type", "qty", "ref_type", "ref_id", "moved_at", "memo"])}
    return pack(data, total, len(rows), "inventory_movements.moved_at 최신순", [{"label": "재고 관리", "path": "/app/inventory"}])


def _expenses(ctx, inp):
    ws = ctx.membership.workspace_id
    stmt = select(Expense).where(Expense.workspace_id == ws, Expense.deleted_at.is_(None))
    stmt = apply_period(stmt, Expense.expense_date, inp)
    rows = ctx.db.scalars(stmt.order_by(Expense.expense_date.desc(), Expense.id.desc())).all()
    by_cat = {}; by_payee = {}
    for r in rows:
        cname = r.category.name if r.category else "미분류"
        by_cat.setdefault(cname, {"category_name": cname, "total_amount": 0.0, "count": 0})
        by_cat[cname]["total_amount"] += num(r.amount); by_cat[cname]["count"] += 1
        pname = r.payee or (r.customer_id and f"거래처#{r.customer_id}") or "미기재"
        by_payee.setdefault(pname, {"payee": pname, "total_amount": 0.0, "count": 0})
        by_payee[pname]["total_amount"] += num(r.amount); by_payee[pname]["count"] += 1
    data = {"total_amount": sum(num(r.amount) for r in rows), "count": len(rows),
            "by_category": sorted(by_cat.values(), key=lambda x: x["total_amount"], reverse=True),
            "by_payee": sorted(by_payee.values(), key=lambda x: x["total_amount"], reverse=True)[:inp.limit],
            "expenses": rows_to_dicts(rows[:inp.limit], ["id", "expense_date", "amount", "payee", "payment_method", "customer_id", "category_id"])}
    return pack(data, len(rows), min(len(rows), inp.limit), "expenses.expense_date 기준. 기존 경비 카테고리 사용", [{"label": "경비 관리", "path": "/app/expenses"}])


def _customers(ctx, inp):
    ws = ctx.membership.workspace_id
    if inp.customer_id and not ctx.db.scalar(select(Customer.id).where(Customer.workspace_id == ws, Customer.id == inp.customer_id)):
        raise NotFoundError("거래처를 찾을 수 없습니다")
    stmt = select(Customer).where(Customer.workspace_id == ws, Customer.deleted_at.is_(None), Customer.is_active.is_(True))
    if inp.query:
        stmt = stmt.where(Customer.name.contains(inp.query))
    if inp.relation:
        stmt = stmt.where((Customer.relation == inp.relation) | (Customer.relation == "both") | (Customer.relation.is_(None)))
    if inp.customer_id:
        stmt = stmt.where(Customer.id == inp.customer_id)
    total = count_rows(ctx.db, stmt)
    rows = ctx.db.scalars(stmt.order_by(Customer.name).limit(inp.limit)).all()
    result = rows_to_dicts(rows, ["id", "name", "type", "biz_no", "relation", "is_active"])
    activities = []
    for c in rows[: min(len(rows), 5)]:
        sales_total = ctx.db.scalar(select(func.coalesce(func.sum(Sale.total_amount), 0)).where(Sale.workspace_id == ws, Sale.customer_id == c.id, Sale.status != "cancelled")) or 0
        purchase_total = ctx.db.scalar(select(func.coalesce(func.sum(Purchase.total_amount), 0)).where(Purchase.workspace_id == ws, Purchase.customer_id == c.id, Purchase.status != "cancelled")) or 0
        expense_total = ctx.db.scalar(select(func.coalesce(func.sum(Expense.amount), 0)).where(Expense.workspace_id == ws, Expense.customer_id == c.id)) or 0
        activities.append({"customer_id": c.id, "customer_name": c.name, "sales_total": num(sales_total), "purchase_total": num(purchase_total), "expense_total": num(expense_total)})
    return pack({"customers": result, "activity_summary": activities}, total, len(result), "활성 거래처와 동일 워크스페이스 매출/매입/경비 합계", [{"label": "거래처 관리", "path": "/app/customers"}])


def _account_overview(ctx, inp):
    ws = ctx.membership.workspace_id
    rows = ctx.db.scalars(select(PersonalAccount).where(PersonalAccount.workspace_id == ws, PersonalAccount.deleted_at.is_(None)).order_by(PersonalAccount.id)).all()
    active = [r for r in rows if r.is_active]
    by_type = {"cash": 0.0, "bank": 0.0, "card": 0.0}
    for r in active:
        by_type[r.type] = by_type.get(r.type, 0.0) + num(r.balance)
    data = {"accounts": rows_to_dicts(rows, ["id", "name", "type", "initial_balance", "balance", "is_active"]),
            "active_account_count": len(active), "by_type": by_type,
            "asset_total": by_type.get("cash", 0.0) + by_type.get("bank", 0.0),
            "card_balance_total": by_type.get("card", 0.0),
            "basis_note": "cash+bank는 자산 합계, card는 결제수단/부채 성격으로 분리"}
    return pack(data, len(rows), len(rows), "활성 계좌 잔액 합계. cash+bank와 card 분리", [{"label": "계좌 관리", "path": "/app/personal/accounts"}])


def _txns(ctx, inp):
    ws = ctx.membership.workspace_id
    if inp.account_id and not ctx.db.scalar(select(PersonalAccount.id).where(PersonalAccount.workspace_id == ws, PersonalAccount.id == inp.account_id)):
        raise NotFoundError("계좌를 찾을 수 없습니다")
    stmt = select(PersonalTransaction).where(PersonalTransaction.workspace_id == ws, PersonalTransaction.deleted_at.is_(None))
    stmt = apply_period(stmt, PersonalTransaction.txn_date, inp)
    if inp.account_id:
        stmt = stmt.where(PersonalTransaction.account_id == inp.account_id)
    total = count_rows(ctx.db, stmt)
    rows = ctx.db.scalars(stmt.order_by(PersonalTransaction.txn_date.desc(), PersonalTransaction.id.desc()).offset(inp.offset).limit(inp.limit)).all()
    data = {"transactions": rows_to_dicts(rows, ["id", "account_id", "category_id", "txn_date", "type", "amount", "payment_method", "memo"])}
    return pack(data, total, len(rows), "deleted_at이 없는 유효 거래만 포함. 취소/삭제 거래 제외", [{"label": "수입·지출 관리", "path": "/app/personal/transactions"}])


def _finance_summary(ctx, inp):
    ws = ctx.membership.workspace_id
    stmt = select(PersonalTransaction).where(PersonalTransaction.workspace_id == ws, PersonalTransaction.deleted_at.is_(None))
    stmt = apply_period(stmt, PersonalTransaction.txn_date, inp)
    rows = ctx.db.scalars(stmt).all()
    income = sum(num(r.amount) for r in rows if r.type == "income")
    expense = sum(num(r.amount) for r in rows if r.type == "expense")
    # 전월 비교는 조회 기간과 무관하게 최근 두 달의 실제 유효 거래만 사용
    all_rows = ctx.db.scalars(select(PersonalTransaction).where(PersonalTransaction.workspace_id == ws, PersonalTransaction.deleted_at.is_(None))).all()
    monthly = {}
    for r in all_rows:
        key = f"{r.txn_date.year:04d}-{r.txn_date.month:02d}"
        monthly.setdefault(key, {"month": key, "income": 0.0, "expense": 0.0})
        monthly[key]["income" if r.type == "income" else "expense"] += num(r.amount)
    trend = sorted(monthly.values(), key=lambda x: x["month"])
    comparison = None
    if len(trend) >= 2:
        prev, cur = trend[-2], trend[-1]
        comparison = {"previous_month": prev, "current_month": cur,
                      "income_change": cur["income"] - prev["income"], "expense_change": cur["expense"] - prev["expense"]}
    data = {"income_total": income, "expense_total": expense, "net_income": income - expense,
            "net_income_note": "기간 수입-지출이며 현재 총자산이 아님", "monthly_trend": trend[-12:], "month_comparison": comparison}
    return pack(data, len(rows), len(rows), "유효 개인 거래 txn_date/type/amount 합계. 취소 거래 제외", [{"label": "소비 분석", "path": "/app/personal/analytics"}])


def _spending(ctx, inp):
    ws = ctx.membership.workspace_id
    stmt = select(PersonalTransaction, PersonalCategory).join(PersonalCategory, PersonalTransaction.category_id == PersonalCategory.id, isouter=True).where(
        PersonalTransaction.workspace_id == ws, PersonalTransaction.deleted_at.is_(None), PersonalTransaction.type == "expense"
    )
    stmt = apply_period(stmt, PersonalTransaction.txn_date, inp)
    rows = ctx.db.execute(stmt).all()
    by_cat = {}
    for t, c in rows:
        name = c.name if c else "미분류"
        x = by_cat.setdefault(name, {"category_id": t.category_id, "category_name": name, "total_amount": 0.0, "count": 0})
        x["total_amount"] += num(t.amount); x["count"] += 1
    cats = sorted(by_cat.values(), key=lambda x: x["total_amount"], reverse=True)
    total = sum(x["total_amount"] for x in cats)
    for x in cats:
        x["ratio"] = x["total_amount"] / total if total else 0.0
    return pack({"categories": cats, "largest_category": cats[0] if cats else None}, len(rows), len(cats), "유효 지출 거래의 카테고리별 합계", [{"label": "소비 분석", "path": "/app/personal/analytics"}])


def _schedule_todos(ctx, inp):
    ws = ctx.membership.workspace_id
    today = date.today()
    sstmt = select(PersonalSchedule).where(PersonalSchedule.workspace_id == ws, PersonalSchedule.deleted_at.is_(None))
    schedules = ctx.db.scalars(sstmt.order_by(PersonalSchedule.start_at)).all()
    def in_period(s):
        d = s.start_at.date()
        return (not inp.from_date or d >= inp.from_date) and (not inp.to_date or d <= inp.to_date)
    period_rows = [s for s in schedules if in_period(s)][:inp.limit]
    today_rows = [s for s in schedules if s.start_at.date() == today][:inp.limit]
    upcoming = [s for s in schedules if s.start_at.date() >= today][:inp.limit]
    tstmt = select(PersonalTodo).where(PersonalTodo.workspace_id == ws, PersonalTodo.deleted_at.is_(None))
    todos = ctx.db.scalars(tstmt.order_by(PersonalTodo.due_date.is_(None).asc(), PersonalTodo.due_date.asc(), PersonalTodo.id)).all()
    pending = [t for t in todos if t.status == "pending"]
    overdue = [t for t in pending if t.due_date and t.due_date < today]
    done = [t for t in todos if t.status == "done"]
    data = {"today_schedules": rows_to_dicts(today_rows, ["id", "title", "start_at", "end_at", "all_day"]),
            "period_schedules": rows_to_dicts(period_rows, ["id", "title", "start_at", "end_at", "all_day"]),
            "upcoming_schedules": rows_to_dicts(upcoming, ["id", "title", "start_at", "end_at", "all_day"]),
            "pending_todos": rows_to_dicts(pending[:inp.limit], ["id", "title", "due_date", "status", "priority"]),
            "overdue_todos": rows_to_dicts(overdue[:inp.limit], ["id", "title", "due_date", "status", "priority"]),
            "completed_todos": rows_to_dicts(done[:inp.limit] if inp.include_completed else [], ["id", "title", "due_date", "status", "priority"])}
    return pack(data, len(schedules) + len(todos), len(period_rows) + len(pending[:inp.limit]), "일정 start_at, 할일 due_date/status 기준. 날짜는 서버 로컬 달력 기준", [{"label": "일정/할 일", "path": "/app/personal/schedules"}])


def _documents(ctx, inp):
    ws = ctx.membership.workspace_id
    stmt = select(PersonalDocument).where(PersonalDocument.workspace_id == ws, PersonalDocument.deleted_at.is_(None))
    if inp.query:
        stmt = stmt.where(PersonalDocument.title.contains(inp.query))
    if inp.doc_category:
        stmt = stmt.where(PersonalDocument.doc_category == inp.doc_category)
    candidates = ctx.db.scalars(stmt.order_by(PersonalDocument.created_at.desc())).all()
    if inp.tag:
        candidates = [r for r in candidates if inp.tag in (r.tags or [])]
    total = len(candidates)
    rows = candidates[inp.offset:inp.offset + inp.limit]
    data = {"documents": rows_to_dicts(rows, ["id", "file_id", "title", "doc_category", "doc_date", "description", "tags", "expires_at", "created_at"]),
            "note": "메타데이터만 반환. 원본 파일 내용과 OCR 전문은 포함하지 않음"}
    return pack(data, total, len(rows), "personal_documents 메타데이터 검색. 원본 파일/OCR 전문 제외", [{"label": "개인 문서함", "path": "/app/personal/documents"}])


def _workspace_context(ctx, inp):
    m = ctx.membership; ws = m.workspace
    modules = ctx.db.scalars(select(ModuleSetting).where(ModuleSetting.workspace_id == ws.id)).all()
    enabled = {x.module_code: bool(x.enabled) for x in modules}
    data = {"workspace": {"id": ws.id, "name": ws.name, "type": ws.type},
            "current_user": {"id": ctx.user.id, "role": m.role},
            "enabled_modules": enabled,
            "available_modules": list(modules_for_type(ws.type).keys())}
    return pack(data, 1, 1, "현재 인증 사용자의 워크스페이스/역할/모듈 설정", [{"label": "워크스페이스 홈", "path": "/app"}])


def _review_jobs(ctx, inp, statuses, label):
    ws = ctx.membership.workspace_id
    stmt = select(ReviewJob).where(ReviewJob.workspace_id == ws, ReviewJob.deleted_at.is_(None), ReviewJob.status.in_(statuses))
    total = count_rows(ctx.db, stmt)
    rows = ctx.db.scalars(stmt.order_by(ReviewJob.created_at.desc()).offset(inp.offset).limit(inp.limit)).all()
    data = {"reviews": rows_to_dicts(rows, ["id", "status", "doc_type_code", "target_code", "registered_record_type", "registered_record_id", "created_at"])}
    return pack(data, total, len(rows), label, [{"label": "AI 문서 검토", "path": "/app/ai-documents"}])


def _ai_status(ctx, inp):
    ws = ctx.membership.workspace_id
    rows = ctx.db.scalars(select(ReviewJob.status, func.count()).where(ReviewJob.workspace_id == ws, ReviewJob.deleted_at.is_(None)).group_by(ReviewJob.status)).all()
    counts = {s: c for s, c in rows}
    recent = ctx.db.scalars(select(ReviewJob).where(ReviewJob.workspace_id == ws, ReviewJob.deleted_at.is_(None)).order_by(ReviewJob.created_at.desc()).limit(inp.limit)).all()
    return pack({"status_counts": counts, "recent_reviews": rows_to_dicts(recent, ["id", "status", "doc_type_code", "target_code", "created_at"])}, sum(counts.values()), len(recent), "review_jobs 상태별 건수와 최근 문서 처리 현황", [{"label": "AI 문서 분석", "path": "/app/ai-documents"}])


@dataclass
class ToolContext:
    db: Session
    membership: Membership
    user: Any


TOOLS: dict[str, ToolSpec] = {}
def reg(code, name, desc, types, module, inp_model, handler, domain):
    TOOLS[code] = ToolSpec(code, name, desc, types, module, MemberRole.VIEWER, inp_model, handler, domain=domain)

reg("b2b_sales_overview", "매출 현황 조회", "기간별 매출, 견적/확정 구분, 월별 추이, 거래처별 매출, 상태별 집계", BUSINESS, "sales", SearchToolInput, _sales, "b2b")
reg("b2b_receivables_overview", "미수금·수금 조회", "미수금 현황, 거래처별 미수금, 부분 수금, 수금 내역", BUSINESS, "sales", ToolInputBase, _receivables, "b2b")
reg("b2b_purchase_overview", "매입 현황 조회", "기간별 매입, 발주 상태별 집계, 공급업체별 매입", BUSINESS, "purchases", SearchToolInput, _purchase_overview, "b2b")
reg("b2b_receiving_status", "입고 현황 조회", "부분 입고, 미입고 발주, 잔여 입고 수량, 입고 내역", BUSINESS, "purchases", ToolInputBase, _receiving, "b2b")
reg("b2b_product_inventory_search", "상품·재고 조회", "상품 검색, 현재 재고, 재고 부족 후보, 재고/서비스 상품 구분", BUSINESS, "inventory", ProductToolInput, _product_inventory, "b2b")
reg("b2b_inventory_movements", "재고 변동 이력 조회", "입고·출고·조정 이력", BUSINESS, "inventory", ProductToolInput, _movements, "b2b")
reg("b2b_expense_overview", "경비 현황 조회", "기간별 경비, 카테고리별 집계, 거래처/지급처별 경비", BUSINESS, "expenses", ToolInputBase, _expenses, "b2b")
reg("b2b_customer_directory", "거래처·거래 현황 조회", "고객사/공급업체 검색 및 거래처별 매출·매입·경비 현황", BUSINESS, "customers", CustomerToolInput, _customers, "b2b")
reg("b2c_account_overview", "개인 자산·계좌 조회", "계좌 목록, 활성 계좌, 은행/현금 자산, 카드 부채 분리", PERSONAL, "accounts", ToolInputBase, _account_overview, "b2c")
reg("b2c_account_transactions", "계좌별 거래 조회", "계좌별 또는 전체 거래 내역", PERSONAL, "transactions", AccountToolInput, _txns, "b2c")
reg("b2c_finance_summary", "수입·지출 요약 조회", "기간별 수입/지출/순수입, 월별 추이, 전월 대비 변화", PERSONAL, "transactions", ToolInputBase, _finance_summary, "b2c")
reg("b2c_spending_analysis", "소비 분석 조회", "카테고리별 소비 집계와 가장 큰 지출 카테고리", PERSONAL, "transactions", ToolInputBase, _spending, "b2c")
reg("b2c_recent_transactions", "최근 거래 조회", "최근 수입·지출 거래 내역", PERSONAL, "transactions", AccountToolInput, _txns, "b2c")
reg("b2c_schedule_todo_overview", "일정·할 일 조회", "오늘/기간/예정 일정, 미완료·기한 초과·완료 할 일", PERSONAL, "schedules", ScheduleTodoInput, _schedule_todos, "b2c")
reg("b2c_document_search", "개인 문서 메타데이터 검색", "문서 제목/유형/태그/최근 문서 메타데이터 조회", PERSONAL, "documents", DocumentToolInput, _documents, "b2c")
reg("common_workspace_context", "현재 워크스페이스·권한 조회", "현재 워크스페이스, 사용자 역할, 활성 모듈", ALL_WS, "ai_assistant", ToolInputBase, _workspace_context, "common")
reg("common_ai_document_status", "AI 문서 처리 현황 조회", "최근 AI 문서 처리 현황과 상태별 집계", ALL_WS, "ai_assistant", ToolInputBase, _ai_status, "common")
reg("common_review_needed_documents", "검토 필요 문서 조회", "검토 대기/검증/수정 필요 문서 목록", ALL_WS, "ai_assistant", ToolInputBase, lambda c, i: _review_jobs(c, i, ("pending", "validated", "needs_edit"), "pending/validated/needs_edit 상태 검토 문서"), "common")
reg("common_registered_documents", "등록 완료 문서 조회", "실제 업무 등록이 완료된 문서 이력", ALL_WS, "ai_assistant", ToolInputBase, lambda c, i: _review_jobs(c, i, ("registered",), "registered 상태 문서"), "common")
reg("common_failed_documents", "처리 실패 문서 조회", "반려/등록 실패/취소 문서 목록", ALL_WS, "ai_assistant", ToolInputBase, lambda c, i: _review_jobs(c, i, ("rejected", "register_failed", "cancelled"), "rejected/register_failed/cancelled 상태 문서"), "common")


def public_tool_specs(db: Session, membership: Membership) -> list[dict]:
    ws_type = membership.workspace.type
    settings_rows = db.scalars(select(ModuleSetting).where(ModuleSetting.workspace_id == membership.workspace_id)).all()
    enabled = {row.module_code: bool(row.enabled) for row in settings_rows}
    out = []
    for spec in TOOLS.values():
        if ws_type not in spec.workspace_types:
            continue
        if spec.module_code not in modules_for_type(ws_type):
            continue
        if enabled.get(spec.module_code) is False:
            continue
        out.append({
            "code": spec.code, "name": spec.name, "description": spec.description, "domain": spec.domain,
            "workspace_types": spec.workspace_types, "module_code": spec.module_code,
            "min_role": spec.min_role.value, "input_schema": spec.input_model.model_json_schema(),
            "output_schema": ToolResultEnvelope.model_json_schema(), "max_rows": spec.max_rows,
            "timeout_seconds": spec.timeout_seconds,
        })
    return out


def _check_module(db: Session, membership: Membership, spec: ToolSpec):
    ws = membership.workspace
    if ws.type not in spec.workspace_types:
        raise _err("현재 워크스페이스 유형에서는 사용할 수 없는 도구입니다", "TOOL_FORBIDDEN", 403)
    if spec.module_code not in modules_for_type(ws.type):
        raise _err("현재 워크스페이스 유형에서 지원하지 않는 모듈입니다", "MODULE_DISABLED", 403)
    setting = db.scalar(select(ModuleSetting).where(ModuleSetting.workspace_id == ws.id, ModuleSetting.module_code == spec.module_code))
    if setting is not None and not setting.enabled:
        raise _err("비활성화된 모듈의 데이터는 조회할 수 없습니다", "MODULE_DISABLED", 403)
    if not role_at_least(membership.role, spec.min_role):
        raise _err("도구 조회 권한이 없습니다", "FORBIDDEN", 403)


def execute_tool(db: Session, membership: Membership, user, tool_code: str, raw_input: dict,
                 conversation_id=None, message_id=None) -> tuple[AssistantToolRun, ToolResultEnvelope]:
    spec = TOOLS.get(tool_code)
    started = time.monotonic()
    run = None
    try:
        if spec is None:
            raise _err("허용되지 않은 조회 도구입니다", "TOOL_NOT_FOUND", 404)
        if "workspace_id" in raw_input or "sql" in raw_input or "table" in raw_input or "function" in raw_input or "url" in raw_input:
            raise _err("workspace_id, SQL, 테이블, 함수, URL은 도구 입력으로 지정할 수 없습니다", "TOOL_INPUT_FORBIDDEN", 422)
        _check_module(db, membership, spec)
        try:
            inp = spec.input_model.model_validate(raw_input or {})
        except ValidationError as exc:
            raise ValidationAppError("도구 입력값이 올바르지 않습니다: " + exc.errors()[0].get("msg", "validation error")) from exc
        before_counts = (len(db.new), len(db.dirty), len(db.deleted))
        ctx = ToolContext(db=db, membership=membership, user=user)
        data, total, returned, basis, links = spec.handler(ctx, inp)
        after_counts = (len(db.new), len(db.dirty), len(db.deleted))
        if after_counts != before_counts:
            db.rollback()
            raise _err("조회 도구가 업무 데이터 변경을 시도했습니다", "READONLY_VIOLATION", 500)
        envelope = ToolResultEnvelope(
            tool_code=spec.code, domain=spec.domain,
            period={"from_date": iso(inp.from_date), "to_date": iso(inp.to_date)},
            queried_at=_utcnow(), filters=norm(inp.model_dump(exclude_none=True)), currency="KRW",
            data=norm(data), aggregation_basis=basis, total_count=int(total or 0), returned_count=int(returned or 0),
            limited=bool((total or 0) > (returned or 0)), empty=not bool(total), source_links=links,
        )
        duration = int((time.monotonic() - started) * 1000)
        run = AssistantToolRun(
            conversation_id=conversation_id, message_id=message_id, workspace_id=membership.workspace_id,
            user_id=user.id, tool_code=spec.code, input_json=norm(inp.model_dump(exclude_none=True)),
            result_json=norm(envelope.model_dump(mode="json")), status="completed", duration_ms=duration,
        )
        db.add(run)
        db.commit()
        db.refresh(run)
        return run, envelope
    except Exception as exc:
        db.rollback()
        duration = int((time.monotonic() - started) * 1000)
        code = getattr(exc, "code", "TOOL_EXECUTION_ERROR")
        run = AssistantToolRun(
            conversation_id=conversation_id, message_id=message_id, workspace_id=membership.workspace_id,
            user_id=user.id, tool_code=tool_code[:80], input_json=norm(raw_input or {}), result_json=None,
            status="failed", duration_ms=duration, error_code=str(code)[:40],
        )
        try:
            db.add(run); db.commit(); db.refresh(run)
        except Exception:
            db.rollback()
        raise
