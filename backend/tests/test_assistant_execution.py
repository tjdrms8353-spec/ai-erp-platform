"""5단계-5 승인된 AI 업무 실행 결정적 테스트."""
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select

from app.core.exceptions import AppError
from app.db.models.assistant import AssistantActionExecution, AssistantPendingAction
from app.db.models.b2b import Customer, Expense, Product, Purchase, Sale
from app.db.models.b2c import PersonalAccount, PersonalSchedule, PersonalTodo, PersonalTransaction
from app.db.models.core import AuditLog, Membership
from app.db.session import get_db
from app.main import app
from app.services.assistant import execution as execution_service


@pytest.fixture()
def client(db_session):
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


def _register(client, email, ws_type):
    resp = client.post("/api/v1/auth/register", json={
        "email": email, "password": "password123", "display_name": "사용자", "workspace_type": ws_type,
    })
    assert resp.status_code == 201, resp.text
    token = client.post("/api/v1/auth/login", json={"email": email, "password": "password123"}).json()["access_token"]
    ws = resp.json()["workspaces"][0]["id"]
    return {"ws": ws, "h": {"Authorization": f"Bearer {token}", "X-Workspace-Id": str(ws)}}


@pytest.fixture()
def personal(client):
    ctx = _register(client, "exec-personal@example.com", "PERSONAL")
    resp = client.post("/api/v1/accounts", headers=ctx["h"],
                       json={"name": "실행 통장", "type": "bank", "initial_balance": 1000000})
    assert resp.status_code == 201, resp.text
    ctx["account_id"] = resp.json()["id"]
    return ctx


def _create_approve(client, h, action_type, extracted):
    resp = client.post("/api/v1/assistant/proposals", headers=h, json={
        "action_type": action_type, "extracted": extracted,
    })
    assert resp.status_code == 201, resp.text
    prop = resp.json()
    assert prop["status"] == "pending_approval", prop
    approve = client.post(f"/api/v1/assistant/proposals/{prop['id']}/approve", headers=h,
                          json={"expected_version": prop["version"]})
    assert approve.status_code == 200, approve.text
    return approve.json()


def _execute(client, h, prop, key="exec-key-1"):
    return client.post(f"/api/v1/assistant/proposals/{prop['id']}/execute", headers={
        **h, "Idempotency-Key": key,
    }, json={"expected_version": prop["version"], "confirm": True})


def test_b2c_expense_execution_balance_and_idempotency(personal, client, db_session):
    before_balance = db_session.get(PersonalAccount, personal["account_id"]).balance
    prop = _create_approve(client, personal["h"], "b2c_create_expense", {
        "account_id": personal["account_id"], "txn_date": "2026-12-08", "amount": 15000, "memo": "점심",
    })
    assert db_session.get(PersonalAccount, personal["account_id"]).balance == before_balance
    assert db_session.scalar(select(func.count()).select_from(PersonalTransaction)) == 0

    resp = _execute(client, personal["h"], prop)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["status"] == "completed"
    assert body["result_record_type"] == "personal_transaction"
    assert db_session.scalar(select(func.count()).select_from(PersonalTransaction)) == 1
    account = db_session.get(PersonalAccount, personal["account_id"])
    assert account.balance == Decimal("985000")

    again = _execute(client, personal["h"], prop)
    assert again.status_code == 200, again.text
    assert again.json()["id"] == body["id"]
    assert db_session.scalar(select(func.count()).select_from(PersonalTransaction)) == 1
    assert db_session.get(PersonalAccount, personal["account_id"]).balance == Decimal("985000")

    conflict = _execute(client, personal["h"], prop, key="different-key")
    assert conflict.status_code == 409
    assert db_session.scalar(select(func.count()).select_from(PersonalTransaction)) == 1


def test_execution_requires_approval_and_confirm(personal, client):
    created = client.post("/api/v1/assistant/proposals", headers=personal["h"], json={
        "action_type": "b2c_create_expense",
        "extracted": {"account_id": personal["account_id"], "txn_date": "2026-12-08", "amount": 15000},
    }).json()
    resp = _execute(client, personal["h"], created)
    assert resp.status_code == 409
    approved = _create_approve(client, personal["h"], "b2c_create_expense", {
        "account_id": personal["account_id"], "txn_date": "2026-12-08", "amount": 12000,
    })
    no_confirm = client.post(f"/api/v1/assistant/proposals/{approved['id']}/execute", headers=personal["h"],
                             json={"expected_version": approved["version"], "confirm": False})
    assert no_confirm.status_code == 422


def test_execution_failure_rolls_back_business_and_balance(personal, client, db_session, monkeypatch):
    prop = _create_approve(client, personal["h"], "b2c_create_expense", {
        "account_id": personal["account_id"], "txn_date": "2026-12-08", "amount": 15000,
    })
    original = execution_service.EXECUTION_ADAPTERS["b2c_create_expense"]

    def fail_after_create(db, workspace_id, actor, action, data):
        original(db, workspace_id, actor, action, data)
        raise AppError(detail="결과 연결 실패 시뮬레이션", code="INJECTED_FAILURE", status_code=500)

    monkeypatch.setitem(execution_service.EXECUTION_ADAPTERS, "b2c_create_expense", fail_after_create)
    resp = _execute(client, personal["h"], prop)
    assert resp.status_code == 500, resp.text
    assert db_session.scalar(select(func.count()).select_from(PersonalTransaction)) == 0
    assert db_session.get(PersonalAccount, personal["account_id"]).balance == Decimal("1000000")
    failed_action = db_session.get(AssistantPendingAction, prop["id"])
    assert failed_action.status == "execution_failed"
    failed_execution = db_session.scalar(select(AssistantActionExecution).where(
        AssistantActionExecution.pending_action_id == prop["id"]
    ))
    assert failed_execution is not None
    assert failed_execution.status == "failed"
    assert failed_execution.error_code == "INJECTED_FAILURE"
    assert failed_execution.result_record_id is None

    monkeypatch.setitem(execution_service.EXECUTION_ADAPTERS, "b2c_create_expense", original)
    retry = _execute(client, personal["h"], prop)
    assert retry.status_code == 200, retry.text
    assert retry.json()["retry_count"] == 1
    assert db_session.scalar(select(func.count()).select_from(PersonalTransaction)) == 1
    assert db_session.get(PersonalAccount, personal["account_id"]).balance == Decimal("985000")


def test_b2b_purchase_and_sale_execute_as_drafts(client, db_session):
    ctx = _register(client, "exec-b2b@example.com", "COMPANY")
    customer = client.post("/api/v1/customers", headers=ctx["h"], json={
        "name": "겸용 거래처", "type": "corp", "relation": "both",
    }).json()
    product = client.post("/api/v1/products", headers=ctx["h"], json={
        "sku": "P-EXEC-1", "name": "실행 상품", "price": 50000, "track_inventory": True,
    }).json()

    purchase = _create_approve(client, ctx["h"], "b2b_create_purchase_draft", {
        "customer_id": customer["id"], "order_date": "2026-12-08",
        "items": [{"product_id": product["id"], "qty": 100, "unit_price": 50000}],
    })
    resp = _execute(client, ctx["h"], purchase)
    assert resp.status_code == 200, resp.text
    purchase_row = db_session.get(Purchase, resp.json()["result_record_id"])
    assert purchase_row.status == "draft"
    assert purchase_row.supply_amount == Decimal("5000000.00")
    assert purchase_row.tax_amount == Decimal("500000.00")
    assert purchase_row.total_amount == Decimal("5500000.00")

    sale = _create_approve(client, ctx["h"], "b2b_create_sale_quote", {
        "customer_id": customer["id"], "issue_date": "2026-12-08",
        "items": [{"product_id": product["id"], "qty": 2, "unit_price": 50000}],
    })
    sale_resp = _execute(client, ctx["h"], sale, key="sale-exec-key")
    assert sale_resp.status_code == 200, sale_resp.text
    sale_row = db_session.get(Sale, sale_resp.json()["result_record_id"])
    assert sale_row.status == "quote"
    assert sale_row.supply_amount == Decimal("100000.00")
    assert sale_row.tax_amount == Decimal("10000.00")
    assert sale_row.total_amount == Decimal("110000.00")



def test_remaining_adapters_execute_supported_business_records(client, db_session, personal):
    company = _register(client, "exec-b2b-master@example.com", "COMPANY")

    customer_prop = _create_approve(client, company["h"], "b2b_create_customer", {
        "name": "실행검증거래처", "type": "corp", "relation": "both",
        "email": "exec-check@example.com", "phone": "02-111-2222", "address": "서울시 검증로 1",
    })
    customer_resp = _execute(client, company["h"], customer_prop, key="customer-exec")
    assert customer_resp.status_code == 200, customer_resp.text
    customer = db_session.get(Customer, customer_resp.json()["result_record_id"])
    assert customer.email == "exec-check@example.com"
    assert customer.address == "서울시 검증로 1"

    product_prop = _create_approve(client, company["h"], "b2b_create_product", {
        "sku": "P-MASTER-EXEC", "name": "실행검증상품", "price": 12000, "cost": 8000,
        "description": "실행 어댑터 검증", "safety_stock": 3,
    })
    product_resp = _execute(client, company["h"], product_prop, key="product-exec")
    assert product_resp.status_code == 200, product_resp.text
    product = db_session.get(Product, product_resp.json()["result_record_id"])
    assert product.cost == Decimal("8000")
    assert product.description == "실행 어댑터 검증"

    category = client.post("/api/v1/expense-categories", headers=company["h"], json={"name": "검증경비"}).json()
    expense_prop = _create_approve(client, company["h"], "b2b_create_expense", {
        "category_id": category["id"], "customer_id": customer.id, "expense_date": "2026-12-08",
        "amount": 33000, "payee": "검증처", "payment_method": "법인카드", "memo": "실행 검증",
    })
    expense_resp = _execute(client, company["h"], expense_prop, key="b2b-expense-exec")
    assert expense_resp.status_code == 200, expense_resp.text
    expense = db_session.get(Expense, expense_resp.json()["result_record_id"])
    assert expense.customer_id == customer.id
    assert expense.payment_method == "법인카드"

    income_prop = _create_approve(client, personal["h"], "b2c_create_income", {
        "account_id": personal["account_id"], "txn_date": "2026-12-08", "amount": 50000,
        "payment_method": "계좌이체", "memo": "실행 수입",
    })
    income_resp = _execute(client, personal["h"], income_prop, key="income-exec")
    assert income_resp.status_code == 200, income_resp.text
    assert db_session.get(PersonalAccount, personal["account_id"]).balance == Decimal("1050000")

    schedule_prop = _create_approve(client, personal["h"], "b2c_create_schedule", {
        "title": "실행 검증 일정", "start_at": "2026-12-10T10:00:00", "end_at": "2026-12-10T11:00:00",
        "memo": "실행 메모",
    })
    schedule_resp = _execute(client, personal["h"], schedule_prop, key="schedule-exec")
    assert schedule_resp.status_code == 200, schedule_resp.text
    schedule = db_session.get(PersonalSchedule, schedule_resp.json()["result_record_id"])
    assert schedule.memo == "실행 메모"

    todo_prop = _create_approve(client, personal["h"], "b2c_create_todo", {
        "title": "실행 검증 할 일", "due_date": "2026-12-11", "priority": "high", "memo": "할 일 메모",
    })
    todo_resp = _execute(client, personal["h"], todo_prop, key="todo-exec")
    assert todo_resp.status_code == 200, todo_resp.text
    todo = db_session.get(PersonalTodo, todo_resp.json()["result_record_id"])
    assert todo.description == "할 일 메모"
    assert todo.priority == "high"

    audit = db_session.scalar(select(AuditLog).where(
        AuditLog.action == "assistant_action.executed", AuditLog.entity_id == str(todo_prop["id"])
    ))
    assert audit is not None
    assert audit.summary["record_type"] == "personal_todo"


def test_execution_rejects_version_hash_workspace_and_viewer_violations(personal, client, db_session):
    prop = _create_approve(client, personal["h"], "b2c_create_expense", {
        "account_id": personal["account_id"], "txn_date": "2026-12-08", "amount": 15000,
    })

    wrong_version = client.post(f"/api/v1/assistant/proposals/{prop['id']}/execute", headers={
        **personal["h"], "Idempotency-Key": "wrong-version",
    }, json={"expected_version": prop["version"] + 1, "confirm": True})
    assert wrong_version.status_code == 409

    other = _register(client, "exec-other-ws@example.com", "PERSONAL")
    other_resp = client.post(f"/api/v1/assistant/proposals/{prop['id']}/execute", headers={
        **other["h"], "Idempotency-Key": "other-ws",
    }, json={"expected_version": prop["version"], "confirm": True})
    assert other_resp.status_code == 404

    viewer_ctx = _register(client, "exec-viewer@example.com", "PERSONAL")
    viewer_me = client.get("/api/v1/auth/me", headers=viewer_ctx["h"]).json()
    db_session.add(Membership(workspace_id=personal["ws"], user_id=viewer_me["id"], role="viewer"))
    db_session.flush()
    viewer_h = {**viewer_ctx["h"], "X-Workspace-Id": str(personal["ws"])}
    viewer_resp = client.post(f"/api/v1/assistant/proposals/{prop['id']}/execute", headers={
        **viewer_h, "Idempotency-Key": "viewer-key",
    }, json={"expected_version": prop["version"], "confirm": True})
    assert viewer_resp.status_code == 403

    tampered = _create_approve(client, personal["h"], "b2c_create_expense", {
        "account_id": personal["account_id"], "txn_date": "2026-12-08", "amount": 21000,
    })
    row = db_session.get(AssistantPendingAction, tampered["id"])
    row.payload_json = {**row.payload_json, "amount": 22000}
    db_session.flush()
    hash_resp = client.post(f"/api/v1/assistant/proposals/{tampered['id']}/execute", headers={
        **personal["h"], "Idempotency-Key": "hash-key",
    }, json={"expected_version": tampered["version"], "confirm": True})
    assert hash_resp.status_code == 409
    assert hash_resp.json()["code"] == "APPROVAL_HASH_MISMATCH"

    extra_body = client.post(f"/api/v1/assistant/proposals/{prop['id']}/execute", headers={
        **personal["h"], "Idempotency-Key": "extra-body",
    }, json={"expected_version": prop["version"], "confirm": True, "amount": 1})
    assert extra_body.status_code == 422
    assert db_session.scalar(select(func.count()).select_from(PersonalTransaction)) == 0


def test_interrupted_execution_recovery_marks_failed(personal, client, db_session):
    prop = _create_approve(client, personal["h"], "b2c_create_expense", {
        "account_id": personal["account_id"], "txn_date": "2026-12-08", "amount": 15000,
    })
    action = db_session.get(AssistantPendingAction, prop["id"])
    action.status = "executing"
    execution = AssistantActionExecution(
        pending_action_id=action.id, workspace_id=personal["ws"], executor_id=action.requester_id,
        action_type=action.action_type, approved_version=action.version, approval_hash=action.approval_hash,
        status="executing", idempotency_key="interrupt-key",
    )
    db_session.add(execution)
    db_session.flush()

    recovered = execution_service.recover_interrupted_executions(db_session)
    db_session.commit()

    assert recovered == 1
    db_session.refresh(action)
    db_session.refresh(execution)
    assert execution.status == "failed"
    assert execution.error_code == "EXECUTION_INTERRUPTED"
    assert action.status == "execution_failed"
    assert action.error_code == "EXECUTION_INTERRUPTED"
