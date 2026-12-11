"""승인된 AI 업무 제안의 실제 실행 서비스 — 5단계-5.

안전 원칙:
- LLM·클라이언트는 실행 함수·SQL·테이블을 지정할 수 없다. 서버 고정 허용 목록만 실행한다.
- 실행 데이터는 요청 본문이 아니라 서버에 저장된 승인 payload만 사용한다.
- 승인만으로는 업무 데이터가 변경되지 않으며, 이 모듈의 명시적 실행 요청이 필요하다.
- 상태 전이 + 도메인 서비스 실행 + 결과 연결 + 감사 로그를 하나의 DB 커밋으로 처리한다.
"""
import json
from datetime import datetime, timezone
from decimal import Decimal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError
from app.db.models.assistant import AssistantActionExecution, AssistantPendingAction
from app.db.models.b2b import Customer, ExpenseCategory, Product
from app.db.models.b2c import PersonalAccount, PersonalCategory
from app.db.models.core import Workspace
from app.services.assistant.proposals import (
    WRITE_ROLES,
    _check_access,
    _check_expired,
    approval_hash_of,
    get_proposal,
)
from app.services.assistant.write_tools import WRITE_TOOLS
from app.services.assistant.write_validate import validate_proposal
from app.services.review.adapters import defer_commit

EXECUTION_STATUSES = ("executing", "completed", "failed")


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _err(code: str, detail: str, status: int = 422) -> AppError:
    return AppError(detail=detail, code=code, status_code=status)


class _Actor:
    """기존 도메인 서비스 actor 계약 — 현재 서비스들은 id만 사용한다."""

    def __init__(self, user_id: int):
        self.id = user_id


def _dec(v) -> Decimal:
    return Decimal(str(v))


# ── 업무별 실행 어댑터 — 서버 고정, 임의 함수 실행 불가 ─────────────

def _execute_b2b_customer(db: Session, workspace_id: int, actor, action, data: dict):
    from app.schemas.b2b import CustomerCreate
    from app.services.b2b.customers import create_customer
    req = CustomerCreate(
        name=data["name"], type=data.get("type") or "corp", relation=data.get("relation"),
        biz_no=data.get("biz_no"), ceo=data.get("ceo"), email=data.get("email"), phone=data.get("phone"),
        address=data.get("address"), memo=data.get("memo"),
    )
    obj = create_customer(db, workspace_id, actor, req)
    return "customer", obj.id, {
        "name": obj.name, "type": obj.type, "relation": obj.relation,
        "biz_no": obj.biz_no, "email": obj.email, "phone": obj.phone, "address": obj.address,
        "is_active": obj.is_active,
    }


def _execute_b2b_product(db: Session, workspace_id: int, actor, action, data: dict):
    from app.schemas.b2b import ProductCreate
    from app.services.b2b.products import create_product
    req = ProductCreate(
        sku=data["sku"], name=data["name"], category=data.get("category"), unit=data.get("unit"),
        price=_dec(data.get("price") or 0), cost=_dec(data.get("cost") or 0),
        description=data.get("description"), safety_stock=int(data.get("safety_stock") or 0),
        track_inventory=bool(data.get("track_inventory", True)),
    )
    obj = create_product(db, workspace_id, actor, req)
    return "product", obj.id, {
        "sku": obj.sku, "name": obj.name, "price": str(obj.price), "cost": str(obj.cost or 0),
        "track_inventory": obj.track_inventory, "inventory_changed": False,
    }


def _execute_b2b_expense(db: Session, workspace_id: int, actor, action, data: dict):
    from app.schemas.b2b import ExpenseCreate
    from app.services.b2b.expenses import create_expense
    req = ExpenseCreate(
        category_id=int(data["category_id"]), customer_id=int(data["customer_id"]) if data.get("customer_id") else None,
        expense_date=data["expense_date"], amount=_dec(data["amount"]), payee=data.get("payee"),
        payment_method=data.get("payment_method"), memo=data.get("memo"),
    )
    obj = create_expense(db, workspace_id, actor, req)
    return "expense", obj.id, {
        "expense_date": obj.expense_date.isoformat(), "amount": str(obj.amount),
        "category_id": obj.category_id, "customer_id": obj.customer_id, "payee": obj.payee,
        "payment_method": obj.payment_method,
    }


def _order_items(data: dict, item_cls):
    items = []
    for item in data.get("items") or []:
        items.append(item_cls(
            product_id=int(item["product_id"]) if item.get("product_id") else None,
            description=item.get("description") or item.get("product_name"),
            qty=_dec(item["qty"]), unit_price=_dec(item["unit_price"]),
        ))
    if not items:
        raise _err("ITEMS_REQUIRED", "실행할 품목이 없습니다.")
    return items


def _execute_b2b_purchase(db: Session, workspace_id: int, actor, action, data: dict):
    from app.schemas.b2b import PurchaseCreate, PurchaseItemIn
    from app.services.b2b.purchases import create_purchase
    req = PurchaseCreate(
        customer_id=int(data["customer_id"]), order_date=data.get("order_date"),
        expected_date=data.get("expected_date"), memo=data.get("memo"),
        items=_order_items(data, PurchaseItemIn),
    )
    obj = create_purchase(db, workspace_id, actor, req)
    return "purchase", obj.id, {
        "doc_no": obj.doc_no, "status": obj.status, "supply_amount": str(obj.supply_amount),
        "tax_amount": str(obj.tax_amount), "total_amount": str(obj.total_amount),
        "inventory_changed": False, "ordered": False,
    }


def _execute_b2b_sale(db: Session, workspace_id: int, actor, action, data: dict):
    from app.schemas.b2b import SaleCreate, SaleItemIn
    from app.services.b2b.sales import create_sale
    req = SaleCreate(
        customer_id=int(data["customer_id"]), issue_date=data.get("issue_date"),
        due_date=data.get("due_date"), memo=data.get("memo"),
        items=_order_items(data, SaleItemIn),
    )
    obj = create_sale(db, workspace_id, actor, req)
    return "sale", obj.id, {
        "doc_no": obj.doc_no, "status": obj.status, "supply_amount": str(obj.supply_amount),
        "tax_amount": str(obj.tax_amount), "total_amount": str(obj.total_amount),
        "inventory_changed": False, "shipped": False, "payment_created": False,
    }


def _execute_b2c_transaction(db: Session, workspace_id: int, actor, action, data: dict):
    from app.schemas.b2c import TransactionCreate
    from app.services.b2c.transactions import create_transaction
    txn_type = "income" if action.action_type == "b2c_create_income" else "expense"
    req = TransactionCreate(
        account_id=int(data["account_id"]), category_id=int(data["category_id"]) if data.get("category_id") else None,
        txn_date=data["txn_date"], type=txn_type, amount=_dec(data["amount"]),
        payment_method=data.get("payment_method"), memo=data.get("memo"),
    )
    obj = create_transaction(db, workspace_id, actor, req, idem_key=f"assistant-action:{action.id}:txn")
    account = db.get(PersonalAccount, obj.account_id)
    return "personal_transaction", obj.id, {
        "account_id": obj.account_id, "type": obj.type, "amount": str(obj.amount),
        "txn_date": obj.txn_date.isoformat(), "balance_after": str(account.balance) if account else None,
    }


def _execute_b2c_schedule(db: Session, workspace_id: int, actor, action, data: dict):
    from app.schemas.b2c import ScheduleCreate
    from app.services.b2c.schedules import create_schedule
    req = ScheduleCreate(
        title=data["title"], start_at=data["start_at"], end_at=data.get("end_at"),
        all_day=bool(data.get("all_day", False)), memo=data.get("memo"),
    )
    obj = create_schedule(db, workspace_id, actor, req)
    return "personal_schedule", obj.id, {
        "title": obj.title, "start_at": obj.start_at.isoformat(),
        "end_at": obj.end_at.isoformat() if obj.end_at else None, "all_day": obj.all_day,
    }


def _execute_b2c_todo(db: Session, workspace_id: int, actor, action, data: dict):
    from app.schemas.b2c import TodoCreate
    from app.services.b2c.schedules import create_todo
    req = TodoCreate(
        title=data["title"], description=data.get("memo"), due_date=data.get("due_date"),
        priority=data.get("priority") or "normal",
    )
    obj = create_todo(db, workspace_id, actor, req)
    return "personal_todo", obj.id, {
        "title": obj.title, "due_date": obj.due_date.isoformat() if obj.due_date else None,
        "priority": obj.priority, "status": obj.status, "description": obj.description,
    }


EXECUTION_ADAPTERS = {
    "b2b_create_customer": _execute_b2b_customer,
    "b2b_create_product": _execute_b2b_product,
    "b2b_create_expense": _execute_b2b_expense,
    "b2b_create_purchase_draft": _execute_b2b_purchase,
    "b2b_create_sale_quote": _execute_b2b_sale,
    "b2c_create_income": _execute_b2c_transaction,
    "b2c_create_expense": _execute_b2c_transaction,
    "b2c_create_schedule": _execute_b2c_schedule,
    "b2c_create_todo": _execute_b2c_todo,
}

LINK_PATHS = {
    "customer": "/app/customers", "product": "/app/products", "expense": "/app/expenses",
    "purchase": "/app/purchases", "sale": "/app/sales", "personal_transaction": "/app/transactions",
    "personal_schedule": "/app/schedules", "personal_todo": "/app/todos",
}


def _validate_latest_business_state(db: Session, workspace_id: int, action: AssistantPendingAction) -> None:
    """실행 직전 최신 업무 상태 검증 — 승인 시점 검증을 실행 권한으로 재사용하지 않는다."""
    result = validate_proposal(db, workspace_id, action.action_type, action.payload_json)
    if result["status"] != "ok":
        detail = result["errors"][0] if result["errors"] else "최신 데이터 검증을 통과하지 못했습니다."
        raise _err("EXECUTION_REVALIDATION_FAILED", detail, 409)

    data = action.payload_json or {}
    if action.action_type in ("b2b_create_purchase_draft", "b2b_create_sale_quote"):
        customer = db.scalar(select(Customer).where(
            Customer.id == int(data["customer_id"]), Customer.workspace_id == workspace_id,
            Customer.deleted_at.is_(None),
        ))
        if not customer or not customer.is_active:
            raise _err("INACTIVE_CUSTOMER", "승인 후 거래처가 비활성화되었습니다. 재검토 후 실행해주세요.", 409)
        if action.action_type == "b2b_create_purchase_draft" and customer.relation == "customer":
            raise _err("CUSTOMER_ROLE_MISMATCH", "고객사 전용 거래처는 매입 발주에 사용할 수 없습니다.", 409)
        if action.action_type == "b2b_create_sale_quote" and customer.relation == "supplier":
            raise _err("CUSTOMER_ROLE_MISMATCH", "공급업체 전용 거래처는 매출 견적에 사용할 수 없습니다.", 409)
        product_ids = [int(i["product_id"]) for i in data.get("items") or [] if i.get("product_id")]
        if product_ids:
            products = db.scalars(select(Product).where(
                Product.id.in_(product_ids), Product.workspace_id == workspace_id,
                Product.deleted_at.is_(None), Product.is_active.is_(True),
            )).all()
            if len({p.id for p in products}) != len(set(product_ids)):
                raise _err("INACTIVE_PRODUCT", "승인 후 상품이 비활성화되었거나 삭제되었습니다.", 409)

    if action.action_type == "b2b_create_expense" and data.get("category_id"):
        category = db.get(ExpenseCategory, int(data["category_id"]))
        if not category or category.deleted_at is not None:
            raise _err("INVALID_REFERENCE", "승인 후 경비 분류를 사용할 수 없게 되었습니다.", 409)

    if action.action_type in ("b2c_create_income", "b2c_create_expense"):
        account = db.scalar(select(PersonalAccount).where(
            PersonalAccount.id == int(data["account_id"]), PersonalAccount.workspace_id == workspace_id,
            PersonalAccount.deleted_at.is_(None),
        ))
        if not account or not account.is_active:
            raise _err("INACTIVE_ACCOUNT", "승인 후 계좌가 비활성화되었습니다. 재검토 후 실행해주세요.", 409)
        if data.get("category_id"):
            category = db.scalar(select(PersonalCategory).where(
                PersonalCategory.id == int(data["category_id"]), PersonalCategory.deleted_at.is_(None),
            ))
            if not category or not category.is_active:
                raise _err("INVALID_REFERENCE", "승인 후 거래 분류를 사용할 수 없게 되었습니다.", 409)


def _execution_for_action(db: Session, action_id: int) -> AssistantActionExecution | None:
    return db.scalar(select(AssistantActionExecution).where(
        AssistantActionExecution.pending_action_id == action_id
    ))


def get_execution_result(db: Session, workspace_id: int, action_id: int) -> AssistantActionExecution:
    action = get_proposal(db, workspace_id, action_id)
    execution = _execution_for_action(db, action.id)
    if execution is None or execution.workspace_id != workspace_id:
        raise _err("EXECUTION_NOT_FOUND", "실행 이력을 찾을 수 없습니다.", 404)
    return execution


def _record_failure(db: Session, action_id: int, idem_key: str, executor_id: int,
                    code: str, detail: str) -> None:
    """실행 실패 기록 — 원자적 실행 롤백 후 별도 트랜잭션."""
    try:
        db.rollback()
    except Exception:
        pass
    action = db.get(AssistantPendingAction, action_id)
    if action is None or action.status == "executed":
        return
    execution = _execution_for_action(db, action_id)
    now = _utcnow()
    if execution is None:
        execution = AssistantActionExecution(
            pending_action_id=action.id, workspace_id=action.workspace_id,
            conversation_id=action.conversation_id, message_id=action.message_id,
            executor_id=executor_id, action_type=action.action_type,
            approved_version=action.version, approval_hash=action.approval_hash or "",
            status="failed", idempotency_key=idem_key, started_at=now, completed_at=now,
            retry_count=0,
        )
        db.add(execution)
    else:
        execution.status = "failed"
        execution.completed_at = now
    execution.error_code = code[:40]
    execution.error_detail = detail[:500]
    if action.status in ("approved", "executing", "execution_failed") and action.result_record_id is None:
        action.status = "execution_failed"
    action.error_code = code[:40]
    action.error_detail = detail[:500]
    write_audit(db, "assistant_action.execution_failed", workspace_id=action.workspace_id,
                user_id=executor_id, entity_type="assistant_pending_action", entity_id=action.id,
                summary={"action_type": action.action_type, "error_code": code,
                         "business_data_changed": False})
    db.commit()


def execute_proposal(db: Session, workspace_id: int, user_id: int, role: str, ws_modules: list[str],
                     action_id: int, expected_version: int, confirm: bool,
                     idem_key: str | None = None) -> AssistantActionExecution:
    """승인된 제안을 실제 업무 데이터로 실행 — 단일 원자적 트랜잭션."""
    if not confirm:
        raise _err("EXECUTION_CONFIRM_REQUIRED", "실제 업무 실행에는 명시적 확인이 필요합니다.", 422)
    if role not in WRITE_ROLES:
        raise _err("PROPOSAL_FORBIDDEN", "실제 업무를 실행할 권한이 없습니다.", 403)

    action = get_proposal(db, workspace_id, action_id)
    _check_access(action, user_id, role, ws_modules)
    _check_expired(action)
    key = (idem_key or f"assistant-action:{action.id}")[:128]
    execution = _execution_for_action(db, action.id)

    if execution is not None and execution.status == "completed":
        if execution.idempotency_key != key:
            raise _err("IDEMPOTENCY_CONFLICT", "이미 다른 실행 요청으로 완료된 제안입니다.", 409)
        return execution
    if execution is not None and execution.idempotency_key != key:
        raise _err("IDEMPOTENCY_CONFLICT", "동일 제안에는 다른 멱등키를 사용할 수 없습니다.", 409)
    other_key = db.scalar(select(AssistantActionExecution).where(
        AssistantActionExecution.workspace_id == workspace_id,
        AssistantActionExecution.idempotency_key == key,
        AssistantActionExecution.pending_action_id != action.id,
    ))
    if other_key is not None:
        raise _err("IDEMPOTENCY_CONFLICT", "다른 업무 실행에 사용된 멱등키입니다.", 409)

    if action.status == "executed":
        if execution is not None:
            return execution
        raise _err("ALREADY_EXECUTED", "이미 실행 완료된 제안입니다.", 409)
    if action.status == "executing":
        raise _err("EXECUTION_IN_PROGRESS", "다른 실행 요청이 처리 중입니다. 잠시 후 결과를 확인해주세요.", 409)
    if action.status not in ("approved", "execution_failed"):
        raise _err("NOT_APPROVED", "승인 완료 상태의 제안만 실제 실행할 수 있습니다.", 409)
    if action.status == "execution_failed" and action.result_record_id is not None:
        raise _err("EXECUTION_STATE_CONFLICT", "실행 결과 참조가 남아 있어 자동 재시도할 수 없습니다.", 409)
    if action.version != expected_version:
        raise _err("VERSION_CONFLICT", "제안 내용이 변경되었습니다. 최신 내용을 확인 후 다시 실행해주세요.", 409)
    if not action.approver_id or not action.approved_at or not action.approval_hash:
        raise _err("APPROVAL_INVALID", "승인 정보가 없어 실행할 수 없습니다.", 409)
    current_hash = approval_hash_of(action.action_type, action.payload_json, action.version)
    if current_hash != action.approval_hash:
        raise _err("APPROVAL_HASH_MISMATCH", "승인 이후 제안 데이터가 변경되었습니다. 재승인 후 실행해주세요.", 409)

    spec = WRITE_TOOLS.get(action.action_type)
    adapter = EXECUTION_ADAPTERS.get(action.action_type)
    ws = db.get(Workspace, workspace_id)
    if spec is None or adapter is None or ws is None or ws.type not in spec.ws_types:
        raise _err("EXECUTION_UNSUPPORTED", "해당 업무는 현재 실행 허용 목록에 없습니다.", 422)

    try:
        with defer_commit(db):
            # 1. 원자적 상태 전이 — 동시 실행 중 하나만 성공한다.
            result = db.execute(update(AssistantPendingAction).where(
                AssistantPendingAction.id == action.id,
                AssistantPendingAction.status.in_(("approved", "execution_failed")),
                AssistantPendingAction.version == action.version,
                AssistantPendingAction.approval_hash == action.approval_hash,
            ).values(status="executing"))
            if result.rowcount == 0:
                raise _err("EXECUTION_CONFLICT", "다른 실행 요청이 먼저 처리 중입니다.", 409)
            action.status = "executing"

            # 2. 실행 직전 최신 데이터·권한 대상 재검증
            _validate_latest_business_state(db, workspace_id, action)

            # 3. 실행 이력 생성/재시도 갱신
            now = _utcnow()
            if execution is None:
                execution = AssistantActionExecution(
                    pending_action_id=action.id, workspace_id=workspace_id,
                    conversation_id=action.conversation_id, message_id=action.message_id,
                    executor_id=user_id, action_type=action.action_type,
                    approved_version=action.version, approval_hash=action.approval_hash,
                    status="executing", idempotency_key=key, started_at=now, retry_count=0,
                )
                db.add(execution)
            else:
                execution.status = "executing"
                execution.executor_id = user_id
                execution.started_at = now
                execution.completed_at = None
                execution.error_code = None
                execution.error_detail = None
                execution.retry_count += 1
            db.flush()

            # 4. 승인된 서버 데이터만 기존 도메인 서비스로 실행
            record_type, record_id, payload = adapter(db, workspace_id, _Actor(user_id), action,
                                                      json.loads(json.dumps(action.payload_json, default=str)))

            # 5. 실행 결과 연결 — 같은 트랜잭션
            done = _utcnow()
            execution.status = "completed"
            execution.completed_at = done
            execution.result_record_type = record_type
            execution.result_record_id = record_id
            execution.result_json = payload
            execution.link_path = f"{LINK_PATHS.get(record_type, '/app')}?record_id={record_id}"
            execution.error_code = None
            execution.error_detail = None

            action.status = "executed"
            action.result_record_type = record_type
            action.result_record_id = record_id
            action.error_code = None
            action.error_detail = None

            write_audit(db, "assistant_action.executed", workspace_id=workspace_id,
                        user_id=user_id, entity_type="assistant_pending_action", entity_id=action.id,
                        summary={"action_type": action.action_type, "execution_id": execution.id,
                                 "record_type": record_type, "record_id": record_id,
                                 "approved_version": execution.approved_version,
                                 "business_data_changed": True})
        db.commit()
    except AppError as exc:
        if exc.code == "EXECUTION_CONFLICT":
            # 동시 실행의 패자 요청은 실패가 아니다. 승자가 같은 멱등키로 완료했다면
            # 기존 결과를 반환하고, 아직 실행 중이면 결과 확인을 유도한다.
            try:
                db.rollback()
            except Exception:
                pass
            existing = _execution_for_action(db, action_id)
            if existing is not None and existing.idempotency_key == key:
                if existing.status == "completed":
                    return existing
                if existing.status == "executing":
                    raise _err("EXECUTION_IN_PROGRESS", "다른 실행 요청이 처리 중입니다. 잠시 후 결과를 확인해주세요.", 409) from exc
            raise
        _record_failure(db, action_id, key, user_id, exc.code or "EXECUTION_FAILED", exc.detail or "")
        raise
    except Exception as exc:  # noqa: BLE001 — 실패 기록 후 도메인 오류로 변환
        detail = str(exc)[:500]
        _record_failure(db, action_id, key, user_id, "EXECUTION_FAILED", detail)
        raise _err("EXECUTION_FAILED", f"실행 중 오류가 발생했습니다. 업무 데이터는 롤백되었습니다: {detail[:200]}", 500)

    db.refresh(execution)
    return execution


def recover_interrupted_executions(db: Session) -> int:
    """커밋된 채 executing으로 남은 비정상 실행을 failed로 복구.

    정상 경로에서는 상태 전이와 업무 커밋이 분리되지 않으므로 executing이 영구 커밋되지 않는다.
    운영 중단 등 예외 상황의 방어적 복구용이며, 실행된 업무 결과가 있는 행은 건드리지 않는다.
    """
    rows = db.scalars(select(AssistantActionExecution).where(
        AssistantActionExecution.status == "executing",
        AssistantActionExecution.result_record_id.is_(None),
    )).all()
    for row in rows:
        row.status = "failed"
        row.error_code = "EXECUTION_INTERRUPTED"
        row.error_detail = "실행 중 서버가 중단되어 안전하게 실패 상태로 복구되었습니다."
        action = db.get(AssistantPendingAction, row.pending_action_id)
        if action and action.status == "executing" and action.result_record_id is None:
            action.status = "execution_failed"
            action.error_code = "EXECUTION_INTERRUPTED"
            action.error_detail = row.error_detail
    if rows:
        db.flush()
    return len(rows)
