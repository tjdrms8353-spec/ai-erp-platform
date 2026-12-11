"""5단계-1/2 AI 업무 비서 실제 서버 E2E 검증.

실행 전제: backend uvicorn이 127.0.0.1:8000에서 실행 중이어야 한다.
기존 dev.db 데이터를 삭제하지 않고 고유 suffix의 테스트 사용자/워크스페이스/업무 데이터만 추가한다.
"""
import json
import sys
import time
import urllib.error
import urllib.request
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

BASE = "http://127.0.0.1:8000"
RESULT_PATH = Path.home() / "AppData" / "Local" / "Temp" / "aierp_assistant_e2e_result.json"
RESULTS = []


def record(name, ok, detail=""):
    RESULTS.append({"name": name, "ok": bool(ok), "detail": detail})
    print(("PASS" if ok else "FAIL"), "-", name, (": " + detail if detail else ""))


def request(method, path, token=None, ws=None, body=None, expected=(200,)):
    data = None if body is None else json.dumps(body).encode("utf-8")
    req = urllib.request.Request(BASE + path, data=data, method=method)
    req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    if ws:
        req.add_header("X-Workspace-Id", str(ws))
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            payload = json.loads(resp.read().decode("utf-8") or "null")
            status = resp.status
    except urllib.error.HTTPError as exc:
        raw = exc.read().decode("utf-8")
        try:
            payload = json.loads(raw)
        except Exception:
            payload = {"detail": raw}
        status = exc.code
    if status not in expected:
        raise AssertionError(f"{method} {path} expected {expected}, got {status}: {payload}")
    return status, payload


def register_user(suffix, label, ws_type):
    email = f"assistant-e2e-{suffix}-{label}@test.com"
    status, _ = request("POST", "/api/v1/auth/register", body={
        "email": email,
        "password": "password123",
        "display_name": f"AI비서E2E-{label}",
        "workspace_type": ws_type,
    }, expected=(201,))
    _, login = request("POST", "/api/v1/auth/login", body={"email": email, "password": "password123"})
    token = login["access_token"]
    _, me = request("GET", "/api/v1/auth/me", token=token)
    workspace = next(w for w in me["workspaces"] if w["type"] == ws_type)
    return {"email": email, "token": token, "ws": workspace["id"], "user_id": me["id"]}


def execute(token, ws, tool_code, payload=None, expected=(200,), **extra):
    return request("POST", "/api/v1/assistant/tools/execute", token=token, ws=ws, body={
        "tool_code": tool_code,
        "input": payload or {},
        **extra,
    }, expected=expected)


def seed_data(suffix, biz_ws, other_ws, personal_ws):
    """조회용 최소 업무 데이터 fixture — assistant API가 아닌 기존 업무 테이블에 직접 시드."""
    from app.db.session import SessionLocal
    from app.db.models.b2b import Customer, Expense, ExpenseCategory, Inventory, InventoryMovement, Product, Purchase, PurchaseItem, Sale
    from app.db.models.b2c import PersonalAccount, PersonalDocument, PersonalSchedule, PersonalTodo, PersonalTransaction

    amount = Decimal(str(100000 + (suffix % 1000)))
    purchase_amount = Decimal("55000")
    expense_amount = Decimal("12000")
    income_amount = Decimal("200000")
    personal_expense = Decimal("45000")
    today = date.today()
    now = datetime.now()

    db = SessionLocal()
    try:
        def add_sale(ws_id, doc_suffix, customer_name, value):
            customer = Customer(workspace_id=ws_id, name=customer_name, type="corp", relation="both", is_active=True)
            db.add(customer)
            db.flush()
            sale = Sale(
                workspace_id=ws_id, customer_id=customer.id, doc_no=f"AI-E2E-S-{doc_suffix}",
                issue_date=today, due_date=today + timedelta(days=14), status="issued",
                supply_amount=value, tax_amount=Decimal("0"), total_amount=value,
                paid_amount=Decimal("0"), receivable_amount=value,
            )
            db.add(sale)
            return customer, sale

        customer, sale = add_sale(biz_ws, suffix, f"AI비서E2E거래처{suffix}", amount)
        add_sale(other_ws, suffix, f"다른회사거래처{suffix}", Decimal("999000"))

        product = Product(workspace_id=biz_ws, sku=f"AI-E2E-P-{suffix}", name=f"AI비서E2E상품{suffix}", unit="EA", price=Decimal("1000"), safety_stock=3, is_active=True, track_inventory=True)
        db.add(product)
        db.flush()
        db.add(Inventory(workspace_id=biz_ws, product_id=product.id, quantity=Decimal("2"), location="기본"))
        db.add(InventoryMovement(workspace_id=biz_ws, product_id=product.id, movement_type="in", qty=Decimal("2"), ref_type="e2e_seed", memo="AI 비서 E2E 조회 fixture"))

        purchase = Purchase(workspace_id=biz_ws, customer_id=customer.id, doc_no=f"AI-E2E-PO-{suffix}", order_date=today, expected_date=today + timedelta(days=3), status="ordered", supply_amount=purchase_amount, tax_amount=Decimal("0"), total_amount=purchase_amount)
        db.add(purchase)
        db.flush()
        db.add(PurchaseItem(purchase_id=purchase.id, product_id=product.id, description=product.name, qty=Decimal("5"), unit_price=Decimal("11000"), amount=purchase_amount, received_qty=Decimal("1")))

        category = ExpenseCategory(workspace_id=biz_ws, name=f"AI비서E2E경비{suffix}", is_system=False)
        db.add(category)
        db.flush()
        db.add(Expense(workspace_id=biz_ws, category_id=category.id, expense_date=today, amount=expense_amount, payee=f"AI비서E2E지급처{suffix}", payment_method="bank", customer_id=customer.id))

        account = PersonalAccount(workspace_id=personal_ws, name=f"AI비서E2E통장{suffix}", type="bank", initial_balance=Decimal("0"), balance=income_amount - personal_expense, is_active=True)
        db.add(account)
        db.flush()
        db.add_all([
            PersonalTransaction(workspace_id=personal_ws, account_id=account.id, txn_date=today, type="income", amount=income_amount, memo="AI비서E2E수입"),
            PersonalTransaction(workspace_id=personal_ws, account_id=account.id, txn_date=today, type="expense", amount=personal_expense, memo="AI비서E2E지출"),
            PersonalDocument(workspace_id=personal_ws, title=f"AI비서E2E문서{suffix}", doc_category="테스트", doc_date=today, tags=["ai-e2e"], description="메타데이터 조회 fixture"),
            PersonalSchedule(workspace_id=personal_ws, title=f"AI비서E2E일정{suffix}", start_at=now + timedelta(days=1), all_day=False),
            PersonalTodo(workspace_id=personal_ws, title=f"AI비서E2E할일{suffix}", due_date=today + timedelta(days=1), status="pending", priority="normal"),
        ])
        db.commit()
        return {
            "sale_amount": float(amount),
            "purchase_amount": float(purchase_amount),
            "expense_amount": float(expense_amount),
            "income_amount": float(income_amount),
            "personal_expense": float(personal_expense),
            "asset_total": float(income_amount - personal_expense),
            "sale_id": sale.id,
        }
    except Exception:
        db.rollback()
        raise
    finally:
        db.close()


def main():
    suffix = int(time.time()) % 1000000
    print(f"AI 비서 E2E suffix={suffix}")

    biz = register_user(suffix, "biz", "COMPANY")
    other = register_user(suffix, "other", "COMPANY")
    personal = register_user(suffix, "personal", "PERSONAL")
    fixture = seed_data(suffix, biz["ws"], other["ws"], personal["ws"])

    # ── 도구 목록/워크스페이스 유형 분리 ──
    _, biz_tools = request("GET", "/api/v1/assistant/tools", token=biz["token"], ws=biz["ws"])
    biz_codes = {t["code"] for t in biz_tools}
    record("B2B 도구 목록 제공", "b2b_sales_overview" in biz_codes and "b2c_finance_summary" not in biz_codes, f"{len(biz_codes)}개")
    record("도구 스펙 입력/출력 스키마 제공", all(t.get("input_schema") and t.get("output_schema") and t.get("domain") for t in biz_tools))

    _, personal_tools = request("GET", "/api/v1/assistant/tools", token=personal["token"], ws=personal["ws"])
    personal_codes = {t["code"] for t in personal_tools}
    record("B2C 도구 목록 제공", "b2c_finance_summary" in personal_codes and "b2b_sales_overview" not in personal_codes, f"{len(personal_codes)}개")

    # ── B2B 조회 도구 ──
    _, sales_resp = execute(biz["token"], biz["ws"], "b2b_sales_overview")
    sales = sales_resp["result"]
    record("B2B 매출 현황 조회", sales["data"]["confirmed_sales"]["total_amount"] == fixture["sale_amount"] and sales["total_count"] == 1, sales["aggregation_basis"])
    record("매출 envelope 필수 메타데이터", all(k in sales for k in ("period", "queried_at", "filters", "currency", "aggregation_basis", "total_count", "returned_count", "limited", "empty", "source_links")))
    record("매출 워크스페이스 격리", "다른회사거래처" not in json.dumps(sales, ensure_ascii=False))

    checks = [
        ("b2b_receivables_overview", lambda r: r["data"]["receivable_total"] == fixture["sale_amount"], "B2B 미수금 조회"),
        ("b2b_purchase_overview", lambda r: r["data"]["status_summary"]["ordered"]["total_amount"] == fixture["purchase_amount"], "B2B 매입 현황 조회"),
        ("b2b_receiving_status", lambda r: r["data"]["unreceived_or_partial_items"][0]["remaining_qty"] == 4.0, "B2B 입고 현황 조회"),
        ("b2b_product_inventory_search", lambda r: r["data"]["products"][0]["quantity"] == 2.0 and len(r["data"]["low_stock_candidates"]) == 1, "B2B 상품·재고 조회"),
        ("b2b_inventory_movements", lambda r: r["total_count"] == 1 and r["data"]["movements"][0]["movement_type"] == "in", "B2B 재고 변동 이력 조회"),
        ("b2b_expense_overview", lambda r: r["data"]["total_amount"] == fixture["expense_amount"], "B2B 경비 현황 조회"),
        ("b2b_customer_directory", lambda r: r["data"]["activity_summary"][0]["sales_total"] == fixture["sale_amount"], "B2B 거래처 활동 조회"),
    ]
    for code, predicate, name in checks:
        _, resp = execute(biz["token"], biz["ws"], code)
        record(name, predicate(resp["result"]), resp["result"]["aggregation_basis"])

    # ── B2C 조회 도구 ──
    personal_checks = [
        ("b2c_account_overview", lambda r: r["data"]["asset_total"] == fixture["asset_total"] and "card" in r["data"]["by_type"], "B2C 계좌·자산 조회"),
        ("b2c_account_transactions", lambda r: r["total_count"] == 2, "B2C 계좌별 거래 조회"),
        ("b2c_finance_summary", lambda r: r["data"]["income_total"] == fixture["income_amount"] and r["data"]["expense_total"] == fixture["personal_expense"], "B2C 수입·지출 요약"),
        ("b2c_spending_analysis", lambda r: r["data"]["categories"][0]["total_amount"] == fixture["personal_expense"], "B2C 소비 분석 조회"),
        ("b2c_recent_transactions", lambda r: r["total_count"] == 2, "B2C 최근 거래 조회"),
        ("b2c_schedule_todo_overview", lambda r: len(r["data"]["upcoming_schedules"]) == 1 and len(r["data"]["pending_todos"]) == 1, "B2C 일정·할 일 조회"),
        ("b2c_document_search", lambda r: r["data"]["documents"][0]["title"].startswith("AI비서E2E문서") and "ocr_text" not in r["data"]["documents"][0], "B2C 문서 메타데이터 검색"),
    ]
    for code, predicate, name in personal_checks:
        _, resp = execute(personal["token"], personal["ws"], code)
        record(name, predicate(resp["result"]), resp["result"]["aggregation_basis"])

    # ── 공통 조회 도구 ──
    _, ctx_resp = execute(biz["token"], biz["ws"], "common_workspace_context")
    record("공통 워크스페이스 문맥 조회", ctx_resp["result"]["data"]["workspace"]["id"] == biz["ws"] and ctx_resp["result"]["data"]["current_user"]["role"] == "owner")
    for code, name in [
        ("common_ai_document_status", "공통 AI 문서 처리 현황"),
        ("common_review_needed_documents", "공통 검토 필요 문서 조회"),
        ("common_registered_documents", "공통 등록 완료 문서 조회"),
        ("common_failed_documents", "공통 처리 실패 문서 조회"),
    ]:
        _, resp = execute(biz["token"], biz["ws"], code)
        record(name, resp["result"]["tool_code"] == code and "aggregation_basis" in resp["result"])

    # ── 대화/메시지/감사 이력 ──
    _, conv = request("POST", "/api/v1/assistant/conversations", token=biz["token"], ws=biz["ws"], body={"title": f"AI비서E2E대화{suffix}"}, expected=(201,))
    _, msg = request("POST", f"/api/v1/assistant/conversations/{conv['id']}/messages", token=biz["token"], ws=biz["ws"], body={"content": "이번 달 매출과 미수금을 확인", "role": "system"}, expected=(201,))
    record("대화 생성 및 메시지 저장", conv["status"] == "active" and msg["role"] == "user", "사용자가 system role을 보내도 user로 강제")

    _, linked = execute(biz["token"], biz["ws"], "b2b_receivables_overview", conversation_id=conv["id"], message_id=msg["id"])
    record("도구 실행 이력 대화 연결", linked["run"]["conversation_id"] == conv["id"] and linked["run"]["message_id"] == msg["id"])
    _, runs = request("GET", "/api/v1/assistant/tool-runs", token=biz["token"], ws=biz["ws"])
    record("도구 실행 감사 이력 조회", runs["total"] >= 1 and any(r["tool_code"] == "b2b_receivables_overview" for r in runs["items"]))

    _, archived = request("POST", f"/api/v1/assistant/conversations/{conv['id']}/archive", token=biz["token"], ws=biz["ws"])
    status, blocked = request("POST", f"/api/v1/assistant/conversations/{conv['id']}/messages", token=biz["token"], ws=biz["ws"], body={"content": "보관 후 추가"}, expected=(422,))
    record("보관 대화 메시지 추가 차단", archived["status"] == "archived" and status == 422, blocked.get("detail", ""))

    # ── 안전 장치 ──
    status, forbidden = execute(biz["token"], biz["ws"], "b2b_sales_overview", {"sql": "select * from sales"}, expected=(422,))
    record("SQL 입력 차단", forbidden.get("code") == "TOOL_INPUT_FORBIDDEN", forbidden.get("detail", ""))
    status, unknown = execute(biz["token"], biz["ws"], "drop_table_or_raw_query", expected=(404,))
    record("임의 함수/테이블 실행 차단", unknown.get("code") == "TOOL_NOT_FOUND")
    status, wrong_ws = execute(personal["token"], personal["ws"], "b2b_sales_overview", expected=(403,))
    record("PERSONAL 워크스페이스 B2B 도구 차단", wrong_ws.get("code") == "TOOL_FORBIDDEN")

    # 다른 사용자/워크스페이스에는 첫 워크스페이스 데이터가 보이지 않는다
    _, other_sales = execute(other["token"], other["ws"], "b2b_sales_overview")
    record("다른 워크스페이스 데이터 미노출", other_sales["result"]["data"]["confirmed_sales"]["total_amount"] == 999000.0 and "AI비서E2E거래처" not in json.dumps(other_sales, ensure_ascii=False))

    passed = sum(1 for r in RESULTS if r["ok"])
    summary = {
        "suffix": suffix,
        "passed": passed,
        "failed": len(RESULTS) - passed,
        "total": len(RESULTS),
        "accounts": {"biz": biz["email"], "personal": personal["email"], "other": other["email"]},
        "workspaces": {"biz": biz["ws"], "personal": personal["ws"], "other": other["ws"]},
        "results": RESULTS,
    }
    RESULT_PATH.write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"RESULT: {passed}/{len(RESULTS)} PASS, detail={RESULT_PATH}")
    return 0 if passed == len(RESULTS) else 1


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Exception as exc:
        record("E2E 스크립트 내부 오류", False, f"{type(exc).__name__}: {exc}")
        print(f"RESULT: 실패, detail={RESULT_PATH}")
        raise
