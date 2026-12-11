"""매입(purchases) 서비스 — 발주 작성/확정/취소, 부분 입고, 재고 자동 증가.

상태 전이: draft(작성) → ordered(확정) → partially_received → received
(언제든 cancelled 가능, 단 입고 이력 있으면 차단)

무결성 규칙:
- 금액은 서버에서 계산(품목 합계 → 공급가 + 부가세 10% → 합계). 클라이언트 총액 신뢰 금지.
- 수정은 draft 상태에서만 가능.
- 입고는 ordered/partially_received에서만, 조건부 UPDATE로 초과 입고·동시 요청 방지.
- 실제 입고 시점에만 재고 증가 — 발주 작성/확정 시 재고 미변경.
- 취소는 입고 이력이 있으면 차단(매입 반품 미설계 — 추후 확장).
"""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError, NotFoundError
from app.db.models.b2b import (
    Customer,
    Product,
    Purchase,
    PurchaseItem,
    PurchaseReceipt,
    PurchaseStatus,
)
from app.db.models.core import AuditLog, User
from app.schemas.b2b import PurchaseCreate, PurchaseUpdate, ReceiptCreate
from app.services.b2b.common import paginate
from app.services.b2b.inventory import _apply_movement
from app.services.core.idempotency import check_idempotency, record_idempotency

VAT_RATE = Decimal("0.10")  # 부가세 10% (KRW 정책, 매출과 동일)


class InvalidStateError(AppError):
    def __init__(self, detail: str):
        super().__init__(detail=detail, code="INVALID_STATE", status_code=422)


class ReceiptExceededError(AppError):
    def __init__(self):
        super().__init__(
            detail="입고 수량이 잔여 발주 수량을 초과합니다",
            code="RECEIPT_EXCEEDED",
            status_code=400,
        )


def _get(db: Session, workspace_id: int, purchase_id: int) -> Purchase:
    purchase = db.scalar(
        select(Purchase).where(
            Purchase.id == purchase_id,
            Purchase.workspace_id == workspace_id,
            Purchase.deleted_at.is_(None),
        )
    )
    if not purchase:
        raise NotFoundError("매입(발주)을 찾을 수 없습니다")
    return purchase


def _validate_supplier(db: Session, workspace_id: int, customer_id: int) -> Customer:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.workspace_id == workspace_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer:
        raise NotFoundError("공급처를 찾을 수 없습니다")
    # 매입은 공급업체 역할(supplier/both)만 — NULL(레거시)은 호환 허용
    if customer.relation == "customer":
        raise AppError(
            detail="고객사 전용 거래처는 매입(발주)에 사용할 수 없습니다",
            code="CUSTOMER_ROLE_MISMATCH", status_code=422)
    return customer


def _validate_product(db: Session, workspace_id: int, product_id: int) -> Product:
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.workspace_id == workspace_id,
            Product.deleted_at.is_(None),
        )
    )
    if not product:
        raise NotFoundError(f"상품(id={product_id})을 찾을 수 없습니다")
    return product


def _build_items(db: Session, workspace_id: int, purchase: Purchase, items_in) -> Decimal:
    """품목 생성 + 공급가 합계 반환. 금액은 서버에서 계산."""
    supply = Decimal("0")
    for it in items_in:
        description = it.description
        if it.product_id:
            product = _validate_product(db, workspace_id, it.product_id)
            if not product.is_active:
                raise AppError(
                    detail=f"비활성화된 상품({product.name})은 신규 거래에 등록할 수 없습니다",
                    code="INACTIVE_PRODUCT", status_code=422)
            if not description:
                description = product.name
        amount = (it.qty * it.unit_price).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
        supply += amount
        db.add(PurchaseItem(
            purchase_id=purchase.id, product_id=it.product_id, description=description,
            qty=it.qty, unit_price=it.unit_price, amount=amount, received_qty=0,
        ))
    return supply


def _apply_amounts(purchase: Purchase, supply: Decimal) -> None:
    """공급가/부가세/합계 계산 — 서버측 단일 계산 지점."""
    purchase.supply_amount = supply
    purchase.tax_amount = (supply * VAT_RATE).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    purchase.total_amount = purchase.supply_amount + purchase.tax_amount


def _next_doc_no(db: Session, workspace_id: int, offset: int = 0) -> str:
    """워크스페이스 내 자동 채번: PO-00001 형식. 재시도 시 offset으로 다음 번호 시도."""
    count = db.scalar(
        select(func.count()).select_from(Purchase).where(Purchase.workspace_id == workspace_id)
    ) or 0
    return f"PO-{count + 1 + offset:05d}"


def list_purchases(db: Session, workspace_id: int, page: int, size: int,
                   from_date: date | None = None, to_date: date | None = None,
                   customer_id: int | None = None, status: str | None = None):
    stmt = select(Purchase).where(
        Purchase.workspace_id == workspace_id, Purchase.deleted_at.is_(None)
    )
    if from_date:
        stmt = stmt.where(Purchase.order_date >= from_date)
    if to_date:
        stmt = stmt.where(Purchase.order_date <= to_date)
    if customer_id:
        stmt = stmt.where(Purchase.customer_id == customer_id)
    if status:
        stmt = stmt.where(Purchase.status == status)
    stmt = stmt.order_by(Purchase.id.desc())
    return paginate(db, stmt, page, size)


def list_pending(db: Session, workspace_id: int, page: int, size: int):
    """미입고 발주 목록 — ordered/partially_received 상태, 입고 예정일순."""
    stmt = select(Purchase).where(
        Purchase.workspace_id == workspace_id,
        Purchase.deleted_at.is_(None),
        Purchase.status.in_([
            PurchaseStatus.ORDERED.value,
            PurchaseStatus.PARTIALLY_RECEIVED.value,
        ]),
    ).order_by(Purchase.expected_date.is_(None), Purchase.expected_date, Purchase.id)
    return paginate(db, stmt, page, size)


def get_purchase(db: Session, workspace_id: int, purchase_id: int) -> Purchase:
    return _get(db, workspace_id, purchase_id)


def create_purchase(db: Session, workspace_id: int, actor: User,
                    req: PurchaseCreate) -> Purchase:
    """발주서(draft) 생성 — 금액 서버 계산, doc_no 자동 채번(중복 시 재시도)."""
    _validate_supplier(db, workspace_id, req.customer_id)

    purchase = Purchase(
        workspace_id=workspace_id,
        customer_id=req.customer_id,
        doc_no=req.doc_no or _next_doc_no(db, workspace_id),
        order_date=req.order_date,
        expected_date=req.expected_date,
        status=PurchaseStatus.DRAFT.value,
        memo=req.memo,
        created_by_id=actor.id,
    )

    # doc_no UNIQUE 경합 시 재채번 재시도
    for attempt in range(5):
        db.add(purchase)
        try:
            db.flush()
            break
        except IntegrityError:
            db.rollback()
            if req.doc_no:
                raise AppError(detail="이미 사용 중인 문서 번호입니다", code="DUPLICATE", status_code=409)
            purchase.id = None
            purchase.doc_no = _next_doc_no(db, workspace_id, offset=attempt + 1)
    else:
        raise AppError(detail="문서 번호 채번에 실패했습니다", code="DOC_NO_CONFLICT", status_code=409)

    supply = _build_items(db, workspace_id, purchase, req.items)
    _apply_amounts(purchase, supply)

    db.add(purchase)
    write_audit(
        db, "purchase.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="purchase", entity_id=purchase.id,
        summary={"doc_no": purchase.doc_no, "total": str(purchase.total_amount)},
    )
    db.commit()
    db.refresh(purchase)
    return purchase


def update_purchase(db: Session, workspace_id: int, actor: User,
                    purchase_id: int, req: PurchaseUpdate) -> Purchase:
    """발주서 수정 — draft 상태에서만 가능."""
    purchase = _get(db, workspace_id, purchase_id)
    if purchase.status != PurchaseStatus.DRAFT.value:
        raise InvalidStateError("작성(draft) 상태에서만 수정할 수 있습니다")

    data = req.model_dump(exclude_unset=True)
    changes = {}
    if data.get("customer_id") is not None:
        _validate_supplier(db, workspace_id, data["customer_id"])
        changes["customer_id"] = data["customer_id"]
        purchase.customer_id = data["customer_id"]
    for field in ("doc_no", "order_date", "expected_date", "memo"):
        if data.get(field) is not None:
            changes[field] = str(data[field])
            setattr(purchase, field, data[field])

    if req.items is not None:
        for item in list(purchase.items):
            db.delete(item)
        db.flush()
        supply = _build_items(db, workspace_id, purchase, req.items)
        _apply_amounts(purchase, supply)
        changes["items"] = "replaced"

    db.add(purchase)
    write_audit(
        db, "purchase.update", workspace_id=workspace_id, user_id=actor.id,
        entity_type="purchase", entity_id=purchase.id, summary=changes,
    )
    db.commit()
    db.refresh(purchase)
    return purchase


def confirm_purchase(db: Session, workspace_id: int, actor: User,
                     purchase_id: int) -> Purchase:
    """발주 확정 — draft → ordered (조건부 UPDATE로 중복 확정 방지)."""
    purchase = _get(db, workspace_id, purchase_id)
    res = db.execute(
        update(Purchase)
        .where(Purchase.id == purchase.id, Purchase.status == PurchaseStatus.DRAFT.value)
        .values(
            status=PurchaseStatus.ORDERED.value,
            order_date=purchase.order_date if purchase.order_date else date.today(),
        )
    )
    if res.rowcount == 0:
        raise InvalidStateError("작성(draft) 상태에서만 확정할 수 있습니다")
    write_audit(
        db, "purchase.confirm", workspace_id=workspace_id, user_id=actor.id,
        entity_type="purchase", entity_id=purchase.id,
    )
    db.commit()
    db.refresh(purchase)
    return purchase


def cancel_purchase(db: Session, workspace_id: int, actor: User,
                    purchase_id: int) -> Purchase:
    """발주 취소 — 입고 이력이 있으면 차단(매입 반품 미설계)."""
    purchase = _get(db, workspace_id, purchase_id)
    if purchase.status == PurchaseStatus.CANCELLED.value:
        raise InvalidStateError("이미 취소된 발주입니다")
    receipt_count = db.scalar(
        select(func.count()).select_from(PurchaseReceipt).where(
            PurchaseReceipt.purchase_id == purchase.id
        )
    ) or 0
    if receipt_count > 0:
        raise AppError(
            detail="입고 내역이 있는 발주는 취소할 수 없습니다(반품 프로세스 미설계)",
            code="PURCHASE_HAS_RECEIPTS",
            status_code=409,
        )

    res = db.execute(
        update(Purchase)
        .where(Purchase.id == purchase.id, Purchase.status != PurchaseStatus.CANCELLED.value)
        .values(status=PurchaseStatus.CANCELLED.value)
    )
    if res.rowcount == 0:
        raise InvalidStateError("이미 취소된 발주입니다")
    write_audit(
        db, "purchase.cancel", workspace_id=workspace_id, user_id=actor.id,
        entity_type="purchase", entity_id=purchase.id,
    )
    db.commit()
    db.refresh(purchase)
    return purchase


def receive(db: Session, workspace_id: int, actor: User,
            purchase_id: int, req: ReceiptCreate, idem_key: str | None = None) -> PurchaseReceipt:
    """입고 등록 — 부분/전체 입고, 재고 자동 증가, 상태 자동 전이.

    입고 기록·누적 수량·재고 증가·변동 이력·상태 변경·감사·멱등을
    단일 트랜잭션(SAVEPOINT)으로 처리 — 일부 실패 시 전체 롤백.
    """
    purchase = _get(db, workspace_id, purchase_id)

    payload = {"purchase_id": purchase_id, **req.model_dump(mode="json")}
    existing = check_idempotency(db, workspace_id, idem_key, payload, "purchase_receipt")
    if existing:
        return db.get(PurchaseReceipt, existing.ref_id)

    try:
        with db.begin_nested():
            # 입고 허용 상태: ordered / partially_received
            res = db.execute(
                update(Purchase)
                .where(
                    Purchase.id == purchase.id,
                    Purchase.status.in_([
                        PurchaseStatus.ORDERED.value,
                        PurchaseStatus.PARTIALLY_RECEIVED.value,
                    ]),
                )
                .values(status=PurchaseStatus.PARTIALLY_RECEIVED.value)
            )
            if res.rowcount == 0:
                if purchase.status == PurchaseStatus.RECEIVED.value:
                    raise InvalidStateError("입고 완료된 발주에는 추가 입고할 수 없습니다")
                if purchase.status == PurchaseStatus.CANCELLED.value:
                    raise InvalidStateError("취소된 발주에는 입고할 수 없습니다")
                raise InvalidStateError("발주 확정(ordered) 후에 입고할 수 있습니다")

            receipt = PurchaseReceipt(
                workspace_id=workspace_id,
                purchase_id=purchase.id,
                received_date=req.received_date,
                items=[],
                memo=req.memo,
            )
            db.add(receipt)
            db.flush()

            receipt_items = []
            for it in req.items:
                # 해당 발주 소속 품목만 허용 — 다른 발주서 품목/없는 품목 차단
                item = db.scalar(
                    select(PurchaseItem).where(
                        PurchaseItem.id == it.purchase_item_id,
                        PurchaseItem.purchase_id == purchase.id,
                    )
                )
                if not item:
                    raise NotFoundError(f"발주 품목(id={it.purchase_item_id})을 찾을 수 없습니다")

                # 원자적 누적: 잔여 수량 초과·동시 입고 경합 차단
                res2 = db.execute(
                    update(PurchaseItem)
                    .where(
                        PurchaseItem.id == item.id,
                        PurchaseItem.received_qty + it.qty <= PurchaseItem.qty,
                    )
                    .values(received_qty=PurchaseItem.received_qty + it.qty)
                )
                if res2.rowcount == 0:
                    raise ReceiptExceededError()

                # product_id 연결 + 재고 관리 대상 품목만 실제 재고 증가 — movement 멱등키로 중복 증가 방지
                if item.product_id:
                    product = db.get(Product, item.product_id)
                    if product is not None and product.track_inventory:
                        _apply_movement(
                            db, workspace_id, item.product_id, it.qty,
                            ref_type="purchase_receipt", ref_id=receipt.id, actor_id=actor.id,
                            idem_key=f"rcpt:{receipt.id}:{item.id}",
                            memo=f"발주 {purchase.doc_no} 입고",
                        )
                receipt_items.append({"purchase_item_id": item.id, "qty": str(it.qty)})

            receipt.items = receipt_items

            # 전 품목 입고 완료 여부 갱신 — received_qty는 bulk update로 expire됐으므로 재조회
            items = db.scalars(
                select(PurchaseItem).where(PurchaseItem.purchase_id == purchase.id)
            ).all()
            if all(i.received_qty >= i.qty for i in items):
                db.execute(
                    update(Purchase)
                    .where(Purchase.id == purchase.id)
                    .values(status=PurchaseStatus.RECEIVED.value)
                )

            record_idempotency(db, workspace_id, idem_key, payload, "purchase_receipt", receipt.id)
            write_audit(
                db, "purchase.receive", workspace_id=workspace_id, user_id=actor.id,
                entity_type="purchase", entity_id=purchase.id,
                summary={"receipt_id": receipt.id, "items": receipt_items},
            )
    except Exception:
        db.rollback()
        raise

    db.commit()
    db.refresh(receipt)
    return receipt


def list_receipts(db: Session, workspace_id: int, purchase_id: int) -> list[PurchaseReceipt]:
    _get(db, workspace_id, purchase_id)
    return list(
        db.scalars(
            select(PurchaseReceipt)
            .where(
                PurchaseReceipt.purchase_id == purchase_id,
                PurchaseReceipt.workspace_id == workspace_id,
            )
            .order_by(PurchaseReceipt.id)
        ).all()
    )


def purchase_history(db: Session, workspace_id: int, purchase_id: int) -> list[AuditLog]:
    """발주 처리 이력 — 생성/수정/확정/입고/취소 감사 로그."""
    _get(db, workspace_id, purchase_id)
    return list(
        db.scalars(
            select(AuditLog)
            .where(
                AuditLog.workspace_id == workspace_id,
                AuditLog.entity_type == "purchase",
                AuditLog.entity_id == str(purchase_id),
            )
            .order_by(AuditLog.id)
        ).all()
    )
