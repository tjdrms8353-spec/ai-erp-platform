"""재고(inventory) 서비스 — 현황 조회, 변동 이력, 수동 조정, 출고 차감.

무결성:
- 재고 차감은 조건부 UPDATE(quantity >= 차감량)로 원자 처리 — SELECT 후 UPDATE 사이의
  경합으로 인한 음수 재고를 방지하고, DB CHECK 제약에만 의존하지 않는다.
- 모든 수량 변경과 movements 기록은 동일 트랜잭션.
- 멱등키로 동일 요청 중복 처리 방지.
"""
from datetime import date, timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError, NotFoundError
from app.db.models.b2b import Inventory, InventoryMovement, MovementType, Product
from app.db.models.core import User
from app.schemas.b2b import AdjustmentCreate
from app.services.b2b.common import paginate
from app.services.core.idempotency import check_idempotency, record_idempotency


class InsufficientStockError(AppError):
    def __init__(self, detail: str = "재고가 부족합니다"):
        super().__init__(detail=detail, code="INSUFFICIENT_STOCK", status_code=409)


def list_inventory(db: Session, workspace_id: int) -> list[dict]:
    """상품별·위치별 재고 현황 (상품 정보 join)."""
    rows = db.execute(
        select(Inventory, Product)
        .join(Product, Product.id == Inventory.product_id)
        .where(
            Inventory.workspace_id == workspace_id,
            Inventory.deleted_at.is_(None),
            Product.deleted_at.is_(None),
        )
        .order_by(Product.sku, Inventory.location)
    ).all()
    return [
        {
            "product_id": p.id,
            "sku": p.sku,
            "product_name": p.name,
            "location": inv.location,
            "quantity": inv.quantity,
            "safety_stock": p.safety_stock,
        }
        for inv, p in rows
    ]


def get_product_stock(db: Session, workspace_id: int, product_id: int) -> list[dict]:
    """상품별 재고(위치별). 상품이 없거나 다른 WS면 404."""
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.workspace_id == workspace_id,
            Product.deleted_at.is_(None),
        )
    )
    if not product:
        raise NotFoundError("상품을 찾을 수 없습니다")
    rows = db.scalars(
        select(Inventory).where(
            Inventory.workspace_id == workspace_id,
            Inventory.product_id == product_id,
            Inventory.deleted_at.is_(None),
        )
    ).all()
    return [
        {
            "product_id": product.id,
            "sku": product.sku,
            "product_name": product.name,
            "location": inv.location,
            "quantity": inv.quantity,
            "safety_stock": product.safety_stock,
        }
        for inv in rows
    ]


def list_movements(db: Session, workspace_id: int, page: int, size: int,
                   product_id: int | None = None,
                   from_date: date | None = None, to_date: date | None = None):
    """재고 변동 이력 — 상품·날짜 필터 + 페이지네이션."""
    stmt = select(InventoryMovement).where(InventoryMovement.workspace_id == workspace_id)
    if product_id:
        stmt = stmt.where(InventoryMovement.product_id == product_id)
    if from_date:
        stmt = stmt.where(InventoryMovement.moved_at >= from_date)
    if to_date:
        # moved_at은 datetime — to_date 당일 포함을 위해 다음 날 미만으로 비교
        stmt = stmt.where(InventoryMovement.moved_at < to_date + timedelta(days=1))
    stmt = stmt.order_by(InventoryMovement.moved_at.desc(), InventoryMovement.id.desc())
    return paginate(db, stmt, page, size)


def _apply_movement(
    db: Session, workspace_id: int, product_id: int, qty_delta,
    ref_type: str, ref_id: int | None, actor_id: int,
    location: str = "기본", idem_key: str | None = None, memo: str | None = None,
) -> InventoryMovement:
    """재고 수량 변경 + movement 기록을 원자적으로 수행한다.

    qty_delta > 0: 입고(증가) / qty_delta < 0: 출고(차감, 조건부 UPDATE로 검증).
    호출부에서 commit — 트랜잭션 경계는 호출 서비스가 관리한다.
    """
    if ref_type == "manual_adjustment":
        mtype = MovementType.ADJUST.value
    else:
        mtype = MovementType.IN.value if qty_delta > 0 else MovementType.OUT.value
    # 멱등키는 DB 전역 UNIQUE — 타 워크스페이스 동일 키 충돌 시 500 대신 409로 응답
    if idem_key:
        collision = db.scalar(
            select(InventoryMovement).where(
                InventoryMovement.idempotency_key == idem_key,
                InventoryMovement.workspace_id != workspace_id,
            )
        )
        if collision is not None:
            raise AppError(
                detail="동일한 멱등키가 이미 사용되었습니다. 새로운 요청에는 새 멱등키를 사용해주세요",
                code="IDEMPOTENCY_CONFLICT", status_code=409)
    inv = db.scalar(
        select(Inventory).where(
            Inventory.workspace_id == workspace_id,
            Inventory.product_id == product_id,
            Inventory.location == location,
            Inventory.deleted_at.is_(None),
        )
    )
    if inv is None:
        if qty_delta < 0:
            raise InsufficientStockError("출고할 재고가 없습니다")
        inv = Inventory(workspace_id=workspace_id, product_id=product_id,
                        quantity=0, location=location)
        db.add(inv)
        db.flush()

    if qty_delta < 0:
        # 원자적 차감: quantity >= 필요량 조건을 만족할 때만 감소 (동시 출고 경합 방지)
        res = db.execute(
            update(Inventory)
            .where(Inventory.id == inv.id, Inventory.quantity >= -qty_delta)
            .values(quantity=Inventory.quantity + qty_delta)
        )
        if res.rowcount == 0:
            raise InsufficientStockError("재고가 부족하여 출고할 수 없습니다")
        # bulk update가 이미 차감 반영 + 세션 객체 expire — 추가로 += 하면 이중 차감됨
    else:
        inv.quantity += qty_delta
        db.add(inv)

    movement = InventoryMovement(
        workspace_id=workspace_id,
        product_id=product_id,
        movement_type=mtype,
        qty=qty_delta,
        ref_type=ref_type,
        ref_id=ref_id,
        by_user_id=actor_id,
        idempotency_key=idem_key,
        memo=memo,
    )
    db.add(movement)
    db.flush()
    return movement


def adjust_stock(db: Session, workspace_id: int, actor: User,
                 req: AdjustmentCreate, idem_key: str | None = None) -> InventoryMovement:
    """수동 재고 조정(증가/감소) — 사유 필수, 멱등키 지원."""
    # 상품이 해당 WS 소속인지 검증
    product = db.scalar(
        select(Product).where(
            Product.id == req.product_id,
            Product.workspace_id == workspace_id,
            Product.deleted_at.is_(None),
        )
    )
    if not product:
        raise NotFoundError("상품을 찾을 수 없습니다")
    if not product.track_inventory:
        raise AppError(
            detail="재고 관리 대상이 아닌 상품은 재고를 조정할 수 없습니다",
            code="INVENTORY_NOT_TRACKED", status_code=422)

    payload = req.model_dump(mode="json")
    existing = check_idempotency(db, workspace_id, idem_key, payload, "inventory_adjustment")
    if existing:
        return db.get(InventoryMovement, existing.ref_id)

    if req.qty == 0:
        raise AppError(detail="조정 수량은 0이 될 수 없습니다", code="VALIDATION_ERROR", status_code=422)

    movement = _apply_movement(
        db, workspace_id, req.product_id, req.qty,
        ref_type="manual_adjustment", ref_id=None, actor_id=actor.id,
        location=req.location, idem_key=idem_key, memo=req.reason,
    )
    record_idempotency(db, workspace_id, idem_key, payload, "inventory_adjustment", movement.id)
    write_audit(
        db, "inventory.adjust", workspace_id=workspace_id, user_id=actor.id,
        entity_type="inventory_movement", entity_id=movement.id,
        summary={"product_id": req.product_id, "qty": str(req.qty), "reason": req.reason},
    )
    db.commit()
    db.refresh(movement)
    return movement


def ship_sale_items(db: Session, workspace_id: int, sale_id: int,
                    items: list, actor_id: int) -> list[InventoryMovement]:
    """매출 품목 출고 — product_id가 있는 품목만 재고 차감(단일 트랜잭션).

    일부 품목 재고 부족 시 예외로 전체 롤백(호출부 트랜잭션).
    movement.idempotency_key는 ship:{sale_id}:{item_id}로 자연 중복 방지.
    """
    movements = []
    for item in items:
        if not item.product_id:
            continue
        # 재고 미관리 상품은 수량 차감·변동 이력을 만들지 않음(서비스성 상품)
        product = db.get(Product, item.product_id)
        if product is not None and not product.track_inventory:
            continue
        mov = _apply_movement(
            db, workspace_id, item.product_id, -item.qty,
            ref_type="sale", ref_id=sale_id, actor_id=actor_id,
            location="기본", idem_key=f"ship:{sale_id}:{item.id}",
            memo=f"매출 {sale_id} 출고",
        )
        movements.append(mov)
    return movements
