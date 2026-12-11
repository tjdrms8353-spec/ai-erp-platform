"""매출(sales) 서비스 — 견적/확정/취소, 수금, 미수금, 출고.

상태 전이: quote → issued → partially_paid → paid (언제든 cancelled 가능, 단 제약 있음)

무결성 규칙:
- 금액은 서버에서 계산(품목 합계 → 공급가 + 부가세 10% → 합계). 클라이언트 총액 신뢰 금지.
- 수정은 quote 상태에서만 가능.
- 수금은 issued/partially_paid에서만, 조건부 UPDATE로 초과 수금·동시 요청 방지.
- 취소는 수금 내역·출고 이력이 있으면 차단(환불/반품 미설계 — 추후 확장).
- 출고는 issued 이후 1회, 실제 출고 시점에만 재고 차감(견적/확정 시 차감하지 않음).
"""
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import case, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError, NotFoundError
from app.db.models.b2b import Customer, Product, Sale, SaleItem, SalePayment, SaleStatus
from app.db.models.core import AuditLog, User
from app.schemas.b2b import PaymentCreate, SaleCreate, SaleUpdate
from app.services.b2b.common import paginate
from app.services.b2b.inventory import ship_sale_items
from app.services.core.idempotency import check_idempotency, record_idempotency

VAT_RATE = Decimal("0.10")  # 부가세 10% (KRW 정책)


class InvalidStateError(AppError):
    def __init__(self, detail: str):
        super().__init__(detail=detail, code="INVALID_STATE", status_code=422)


class ReceivableExceededError(AppError):
    def __init__(self):
        super().__init__(
            detail="수금액이 미수금을 초과합니다",
            code="RECEIVABLE_EXCEEDED",
            status_code=400,
        )


def _get(db: Session, workspace_id: int, sale_id: int) -> Sale:
    sale = db.scalar(
        select(Sale).where(
            Sale.id == sale_id,
            Sale.workspace_id == workspace_id,
            Sale.deleted_at.is_(None),
        )
    )
    if not sale:
        raise NotFoundError("매출을 찾을 수 없습니다")
    return sale


def _validate_customer(db: Session, workspace_id: int, customer_id: int) -> Customer:
    customer = db.scalar(
        select(Customer).where(
            Customer.id == customer_id,
            Customer.workspace_id == workspace_id,
            Customer.deleted_at.is_(None),
        )
    )
    if not customer:
        raise NotFoundError("거래처를 찾을 수 없습니다")
    # 매출은 고객사 역할(customer/both)만 — NULL(레거시)은 호환 허용
    if customer.relation == "supplier":
        raise AppError(
            detail="공급업체 전용 거래처는 매출에 사용할 수 없습니다",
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


def _build_items(db: Session, workspace_id: int, sale: Sale, items_in) -> Decimal:
    """품목 생성 + 공급가 합계 반환. 금액은 서버에서 계산."""
    supply = Decimal("0")
    for i, it in enumerate(items_in):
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
        db.add(SaleItem(
            sale_id=sale.id, product_id=it.product_id, description=description,
            qty=it.qty, unit_price=it.unit_price, amount=amount,
        ))
    return supply


def _apply_amounts(sale: Sale, supply: Decimal) -> None:
    """공급가/부가세/합계/미수금 계산 — 서버측 단일 계산 지점."""
    sale.supply_amount = supply
    sale.tax_amount = (supply * VAT_RATE).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    sale.total_amount = sale.supply_amount + sale.tax_amount
    sale.receivable_amount = sale.total_amount - sale.paid_amount


def _next_doc_no(db: Session, workspace_id: int, offset: int = 0) -> str:
    """워크스페이스 내 자동 채번: S-00001 형식. 재시도 시 offset으로 다음 번호 시도."""
    count = db.scalar(
        select(func.count()).select_from(Sale).where(Sale.workspace_id == workspace_id)
    ) or 0
    return f"S-{count + 1 + offset:05d}"


def list_sales(db: Session, workspace_id: int, page: int, size: int,
               from_date: date | None = None, to_date: date | None = None,
               customer_id: int | None = None, status: str | None = None):
    stmt = select(Sale).where(
        Sale.workspace_id == workspace_id, Sale.deleted_at.is_(None)
    )
    if from_date:
        stmt = stmt.where(Sale.issue_date >= from_date)
    if to_date:
        stmt = stmt.where(Sale.issue_date <= to_date)
    if customer_id:
        stmt = stmt.where(Sale.customer_id == customer_id)
    if status:
        stmt = stmt.where(Sale.status == status)
    stmt = stmt.order_by(Sale.id.desc())
    return paginate(db, stmt, page, size)


def get_sale(db: Session, workspace_id: int, sale_id: int) -> Sale:
    return _get(db, workspace_id, sale_id)


def create_sale(db: Session, workspace_id: int, actor: User, req: SaleCreate) -> Sale:
    """견적(quote) 생성 — 금액 서버 계산, doc_no 자동 채번(중복 시 재시도)."""
    _validate_customer(db, workspace_id, req.customer_id)

    sale = Sale(
        workspace_id=workspace_id,
        customer_id=req.customer_id,
        doc_no=req.doc_no or "",
        issue_date=req.issue_date,
        due_date=req.due_date,
        status=SaleStatus.QUOTE.value,
        memo=req.memo,
        created_by_id=actor.id,
    )
    if req.doc_no:
        sale.doc_no = req.doc_no

    if not req.doc_no:
        sale.doc_no = _next_doc_no(db, workspace_id)

    # doc_no UNIQUE 경합 시 재채번 재시도
    for attempt in range(5):
        db.add(sale)
        try:
            db.flush()
            break
        except IntegrityError:
            db.rollback()
            if req.doc_no:
                raise AppError(detail="이미 사용 중인 문서 번호입니다", code="DUPLICATE", status_code=409)
            # 롤백으로 비워진 PK를 초기화 후 다음 번호로 재채번
            sale.id = None
            sale.doc_no = _next_doc_no(db, workspace_id, offset=attempt + 1)
    else:
        raise AppError(detail="문서 번호 채번에 실패했습니다", code="APP_ERROR", status_code=500)

    supply = _build_items(db, workspace_id, sale, req.items)
    _apply_amounts(sale, supply)
    db.add(sale)
    write_audit(
        db, "sale.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="sale", entity_id=sale.id,
        summary={"doc_no": sale.doc_no, "total": str(sale.total_amount)},
    )
    db.commit()
    db.refresh(sale)
    return sale


def update_sale(db: Session, workspace_id: int, actor: User,
                sale_id: int, req: SaleUpdate) -> Sale:
    """견적 수정 — quote 상태에서만 가능. 품목 지정 시 전체 교체."""
    sale = _get(db, workspace_id, sale_id)
    if sale.status != SaleStatus.QUOTE.value:
        raise InvalidStateError("견적(quote) 상태에서만 수정할 수 있습니다")

    changes = {}
    data = req.model_dump(exclude_unset=True)
    if data.get("customer_id") is not None:
        _validate_customer(db, workspace_id, data["customer_id"])
        changes["customer_id"] = data["customer_id"]
        sale.customer_id = data["customer_id"]
    for field in ("doc_no", "issue_date", "due_date", "memo"):
        if data.get(field) is not None:
            changes[field] = str(data[field])
            setattr(sale, field, data[field])

    if req.items is not None:
        # 기존 품목 삭제 후 재구성(soft delete 없이 물리 삭제 — quote 단계 한정)
        for item in list(sale.items):
            db.delete(item)
        db.flush()
        supply = _build_items(db, workspace_id, sale, req.items)
        _apply_amounts(sale, supply)
        changes["items"] = "replaced"

    db.add(sale)
    write_audit(
        db, "sale.update", workspace_id=workspace_id, user_id=actor.id,
        entity_type="sale", entity_id=sale.id, summary=changes,
    )
    db.commit()
    db.refresh(sale)
    return sale


def issue_sale(db: Session, workspace_id: int, actor: User, sale_id: int) -> Sale:
    """매출 확정 — quote → issued (조건부 UPDATE로 중복 확정 방지).

    재고는 이 시점에 차감하지 않는다. 실제 출고(ship) 시점에 차감.
    """
    sale = _get(db, workspace_id, sale_id)
    res = db.execute(
        update(Sale)
        .where(Sale.id == sale.id, Sale.status == SaleStatus.QUOTE.value)
        .values(
            status=SaleStatus.ISSUED.value,
            issue_date=case((Sale.issue_date.is_(None), date.today()), else_=Sale.issue_date),
        )
    )
    if res.rowcount == 0:
        raise InvalidStateError("견적(quote) 상태에서만 확정할 수 있습니다")
    sale.status = SaleStatus.ISSUED.value
    if sale.issue_date is None:
        sale.issue_date = date.today()
    write_audit(
        db, "sale.issue", workspace_id=workspace_id, user_id=actor.id,
        entity_type="sale", entity_id=sale.id,
    )
    db.commit()
    db.refresh(sale)
    return sale


def cancel_sale(db: Session, workspace_id: int, actor: User, sale_id: int) -> Sale:
    """매출 취소 — 수금 내역 또는 출고 이력이 있으면 차단(환불/반품 미설계)."""
    sale = _get(db, workspace_id, sale_id)
    if sale.status == SaleStatus.CANCELLED.value:
        raise InvalidStateError("이미 취소된 매출입니다")
    payment_count = db.scalar(
        select(func.count()).select_from(SalePayment).where(SalePayment.sale_id == sale.id)
    ) or 0
    if payment_count > 0 or sale.paid_amount > 0:
        raise AppError(
            detail="수금 내역이 있는 매출은 취소할 수 없습니다(환불 프로세스 미설계)",
            code="SALE_HAS_PAYMENTS",
            status_code=409,
        )
    if sale.shipped_at is not None:
        raise AppError(
            detail="출고된 매출은 취소할 수 없습니다(반품 프로세스 미설계)",
            code="SALE_SHIPPED",
            status_code=409,
        )

    res = db.execute(
        update(Sale)
        .where(Sale.id == sale.id, Sale.status != SaleStatus.CANCELLED.value)
        .values(status=SaleStatus.CANCELLED.value)
    )
    if res.rowcount == 0:
        raise InvalidStateError("이미 취소된 매출입니다")
    sale.status = SaleStatus.CANCELLED.value
    write_audit(
        db, "sale.cancel", workspace_id=workspace_id, user_id=actor.id,
        entity_type="sale", entity_id=sale.id,
    )
    db.commit()
    db.refresh(sale)
    return sale


def add_payment(db: Session, workspace_id: int, actor: User,
                sale_id: int, req: PaymentCreate, idem_key: str | None = None) -> SalePayment:
    """수금 등록 — 부분 입금 지원.

    조건부 UPDATE로 미수금 초과·동시 수금 경합을 원자적으로 차단하고,
    수금 기록·누적 갱신·미수금 재계산·상태 전이·감사를 단일 트랜잭션으로 처리한다.
    """
    sale = _get(db, workspace_id, sale_id)

    payload = {"sale_id": sale_id, **req.model_dump(mode="json")}
    existing = check_idempotency(db, workspace_id, idem_key, payload, "sale_payment")
    if existing:
        return db.get(SalePayment, existing.ref_id)

    # 원자적 누적: 상태(issued/partially_paid) + 미수금 한도를 동시에 검증
    res = db.execute(
        update(Sale)
        .where(
            Sale.id == sale.id,
            Sale.status.in_([SaleStatus.ISSUED.value, SaleStatus.PARTIALLY_PAID.value]),
            Sale.paid_amount + req.amount <= Sale.total_amount,
        )
        .values(
            paid_amount=Sale.paid_amount + req.amount,
            receivable_amount=Sale.total_amount - Sale.paid_amount - req.amount,
            status=case(
                (Sale.paid_amount + req.amount >= Sale.total_amount,
                 SaleStatus.PAID.value),
                else_=SaleStatus.PARTIALLY_PAID.value,
            ),
        )
    )
    if res.rowcount == 0:
        if sale.status not in (SaleStatus.ISSUED.value, SaleStatus.PARTIALLY_PAID.value):
            raise InvalidStateError("확정(issued) 상태의 매출에만 수금할 수 있습니다")
        raise ReceivableExceededError()

    payment = SalePayment(
        workspace_id=workspace_id,
        sale_id=sale.id,
        paid_date=req.paid_date,
        amount=req.amount,
        method=req.method,
        memo=req.memo,
    )
    db.add(payment)
    db.flush()
    # bulk update가 이미 paid_amount/receivable/status를 반영했으므로 DB 값으로 동기화
    db.refresh(sale)

    record_idempotency(db, workspace_id, idem_key, payload, "sale_payment", payment.id)
    write_audit(
        db, "sale.payment", workspace_id=workspace_id, user_id=actor.id,
        entity_type="sale", entity_id=sale.id,
        summary={"payment_id": payment.id, "amount": str(req.amount),
                 "paid_amount": str(sale.paid_amount)},
    )
    db.commit()
    db.refresh(payment)
    return payment


def list_payments(db: Session, workspace_id: int, sale_id: int) -> list[SalePayment]:
    _get(db, workspace_id, sale_id)
    return list(
        db.scalars(
            select(SalePayment)
            .where(SalePayment.sale_id == sale_id, SalePayment.workspace_id == workspace_id)
            .order_by(SalePayment.id)
        ).all()
    )


def ship_sale(db: Session, workspace_id: int, actor: User,
              sale_id: int, idem_key: str | None = None) -> Sale:
    """매출 출고 — issued 이후 1회. product_id 연결 품목만 재고 차감(단일 트랜잭션)."""
    sale = _get(db, workspace_id, sale_id)

    payload = {"sale_id": sale_id, "action": "ship"}
    existing = check_idempotency(db, workspace_id, idem_key, payload, "sale_shipment")
    if existing:
        return sale

    # SAVEPOINT로 감싸 일부 품목 재고 부족 시 shipped_at·선행 차감·멱등기록까지 전부 롤백
    try:
        with db.begin_nested():
            # 중복 출고 방지: shipped_at IS NULL 조건으로 원자 설정
            res = db.execute(
                update(Sale)
                .where(
                    Sale.id == sale.id,
                    Sale.status.in_([
                        SaleStatus.ISSUED.value,
                        SaleStatus.PARTIALLY_PAID.value,
                        SaleStatus.PAID.value,
                    ]),
                    Sale.shipped_at.is_(None),
                )
                .values(shipped_at=func.now())
            )
            if res.rowcount == 0:
                if sale.shipped_at is not None:
                    raise AppError(detail="이미 출고된 매출입니다", code="ALREADY_SHIPPED", status_code=409)
                raise InvalidStateError("확정(issued) 이후 상태에서만 출고할 수 있습니다")

            # 품목별 출고 — 재고 부족 시 예외 → 위 블록 전체 롤백
            movements = ship_sale_items(db, workspace_id, sale.id, list(sale.items), actor.id)

            record_idempotency(db, workspace_id, idem_key, payload, "sale_shipment", sale.id)
            write_audit(
                db, "sale.ship", workspace_id=workspace_id, user_id=actor.id,
                entity_type="sale", entity_id=sale.id,
                summary={"movement_ids": [m.id for m in movements]},
            )
    except Exception:
        db.rollback()
        raise
    db.commit()
    db.refresh(sale)
    return sale


def list_receivables(db: Session, workspace_id: int, page: int, size: int):
    """미수금 목록 — receivable > 0인 매출."""
    stmt = select(Sale).where(
        Sale.workspace_id == workspace_id,
        Sale.deleted_at.is_(None),
        Sale.receivable_amount > 0,
        Sale.status.in_([SaleStatus.ISSUED.value, SaleStatus.PARTIALLY_PAID.value]),
    ).order_by(Sale.due_date.is_(None), Sale.due_date, Sale.id)
    return paginate(db, stmt, page, size)


def receivables_by_customer(db: Session, workspace_id: int) -> list[dict]:
    """거래처별 미수금 집계."""
    rows = db.execute(
        select(
            Customer.id, Customer.name,
            func.count(Sale.id).label("sale_count"),
            func.sum(Sale.receivable_amount).label("total_receivable"),
        )
        .join(Sale, Sale.customer_id == Customer.id)
        .where(
            Sale.workspace_id == workspace_id,
            Sale.deleted_at.is_(None),
            Sale.receivable_amount > 0,
            Sale.status.in_([SaleStatus.ISSUED.value, SaleStatus.PARTIALLY_PAID.value]),
        )
        .group_by(Customer.id, Customer.name)
        .order_by(func.sum(Sale.receivable_amount).desc())
    ).all()
    return [
        {"customer_id": cid, "customer_name": name,
         "sale_count": cnt, "total_receivable": total}
        for cid, name, cnt, total in rows
    ]


def sale_history(db: Session, workspace_id: int, sale_id: int) -> list[AuditLog]:
    """매출 처리 이력 — 해당 매출의 모든 감사 로그(생성/수정/확정/수금/출고/취소)."""
    _get(db, workspace_id, sale_id)
    return list(
        db.scalars(
            select(AuditLog)
            .where(
                AuditLog.workspace_id == workspace_id,
                AuditLog.entity_type == "sale",
                AuditLog.entity_id == str(sale_id),
            )
            .order_by(AuditLog.id)
        ).all()
    )
