"""상품(products) 서비스 — CRUD + 워크스페이스 격리 + SKU 중복 검증."""
from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError, NotFoundError
from app.db.models.b2b import Product, PurchaseItem, SaleItem
from app.db.models.core import User
from app.schemas.b2b import ProductCreate, ProductUpdate
from app.services.b2b.common import apply_updates, paginate


class DuplicateError(AppError):
    def __init__(self, detail: str):
        super().__init__(detail=detail, code="DUPLICATE", status_code=409)


def _get(db: Session, workspace_id: int, product_id: int) -> Product:
    product = db.scalar(
        select(Product).where(
            Product.id == product_id,
            Product.workspace_id == workspace_id,
            Product.deleted_at.is_(None),
        )
    )
    if not product:
        raise NotFoundError("상품을 찾을 수 없습니다")
    return product


def _check_sku_unique(db: Session, workspace_id: int, sku: str, exclude_id: int | None = None) -> None:
    stmt = select(Product).where(
        Product.workspace_id == workspace_id,
        Product.sku == sku,
        Product.deleted_at.is_(None),
    )
    if exclude_id is not None:
        stmt = stmt.where(Product.id != exclude_id)
    if db.scalar(stmt):
        raise DuplicateError("이미 사용 중인 SKU입니다")


def list_products(db: Session, workspace_id: int, page: int, size: int,
                  q: str | None = None, category: str | None = None):
    stmt = select(Product).where(
        Product.workspace_id == workspace_id, Product.deleted_at.is_(None)
    )
    if q:
        stmt = stmt.where(Product.name.contains(q) | Product.sku.contains(q))
    if category:
        stmt = stmt.where(Product.category == category)
    stmt = stmt.order_by(Product.id)
    return paginate(db, stmt, page, size)


def get_product(db: Session, workspace_id: int, product_id: int) -> Product:
    return _get(db, workspace_id, product_id)


def create_product(db: Session, workspace_id: int, actor: User, req: ProductCreate) -> Product:
    _check_sku_unique(db, workspace_id, req.sku)
    product = Product(workspace_id=workspace_id, **req.model_dump())
    db.add(product)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise DuplicateError("이미 사용 중인 SKU입니다")
    write_audit(
        db, "product.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="product", entity_id=product.id,
        summary={"sku": product.sku, "name": product.name},
    )
    db.commit()
    db.refresh(product)
    return product


def update_product(db: Session, workspace_id: int, actor: User,
                   product_id: int, req: ProductUpdate) -> Product:
    product = _get(db, workspace_id, product_id)
    data = req.model_dump(exclude_unset=True)
    if data.get("sku"):
        _check_sku_unique(db, workspace_id, data["sku"], exclude_id=product_id)
    # 재고 관리 여부 변경 제한 — 재고 레코드나 거래 이력이 있으면 정합성 보호를 위해 차단
    if "track_inventory" in data and data["track_inventory"] is not None \
            and data["track_inventory"] != product.track_inventory:
        from app.db.models.b2b import Inventory
        has_inventory = db.scalar(
            select(Inventory.id).where(Inventory.product_id == product_id).limit(1)
        )
        has_tx = db.scalar(
            select(SaleItem.id).where(SaleItem.product_id == product_id).limit(1)
        ) or db.scalar(
            select(PurchaseItem.id).where(PurchaseItem.product_id == product_id).limit(1)
        )
        if has_inventory or has_tx:
            raise AppError(
                detail="재고 또는 거래 이력이 있는 상품은 재고 관리 여부를 변경할 수 없습니다",
                code="TRACK_INVENTORY_LOCKED",
                status_code=409,
            )
    changes = apply_updates(product, data)
    db.add(product)
    write_audit(
        db, "product.update", workspace_id=workspace_id, user_id=actor.id,
        entity_type="product", entity_id=product.id, summary=changes,
    )
    db.commit()
    db.refresh(product)
    return product


def delete_product(db: Session, workspace_id: int, actor: User, product_id: int) -> None:
    """소프트 삭제 — 매출·매입 품목으로 사용된 상품은 참조 보호를 위해 차단."""
    product = _get(db, workspace_id, product_id)
    has_sales = db.scalar(
        select(SaleItem.id).where(SaleItem.product_id == product_id).limit(1)
    )
    has_purchases = db.scalar(
        select(PurchaseItem.id).where(PurchaseItem.product_id == product_id).limit(1)
    )
    if has_sales or has_purchases:
        raise AppError(
            detail="매출 또는 매입 이력이 있는 상품은 삭제할 수 없습니다.",
            code="PRODUCT_HAS_TRANSACTIONS",
            status_code=409,
        )
    product.deleted_at = datetime.now(timezone.utc).replace(tzinfo=None)
    db.add(product)
    write_audit(
        db, "product.delete", workspace_id=workspace_id, user_id=actor.id,
        entity_type="product", entity_id=product.id,
    )
    db.commit()
