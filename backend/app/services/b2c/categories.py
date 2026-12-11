"""개인 수입·지출 분류 서비스 — 시스템 기본 분류 지연 시드 + 사용자 정의 분류.

- 시스템 분류(is_system, workspace_id=NULL): 모든 PERSONAL 워크스페이스 공용, 최초 조회 시 자동 생성(멱등)
- 사용자 정의 분류: 해당 워크스페이스 전용, 수정·비활성 가능
- 사용 중인 분류는 삭제 불가 → 비활성(is_active=False)으로 보호
"""
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import AppError, NotFoundError
from app.db.models.b2c import PersonalCategory, PersonalTransaction
from app.db.models.core import User
from app.schemas.b2c import CategoryCreate, CategoryUpdate

SYSTEM_CATEGORIES = {
    "income": ["급여", "부수입", "용돈", "기타 수입"],
    "expense": ["식비", "교통비", "주거비", "통신비", "쇼핑", "의료비", "문화생활", "교육비", "기타 지출"],
}


def ensure_system_categories(db: Session) -> None:
    """시스템 기본 분류 지연 시드 — 이미 있으면 건너뜀(반복 실행 안전).

    flush만 하면 GET 요청(commit 없음)에서 시드가 롤백되어 사라지므로 반드시 commit한다.
    멱등성은 is_system 존재 확인으로 보장한다.
    """
    exists = db.scalar(
        select(PersonalCategory).where(PersonalCategory.is_system.is_(True)).limit(1)
    )
    if exists:
        return
    for type_, names in SYSTEM_CATEGORIES.items():
        for name in names:
            db.add(PersonalCategory(
                workspace_id=None, name=name, type=type_, is_system=True, is_active=True
            ))
    db.commit()


def list_categories(db: Session, workspace_id: int, type_: str | None = None):
    ensure_system_categories(db)
    stmt = select(PersonalCategory).where(
        or_(
            PersonalCategory.workspace_id == workspace_id,
            PersonalCategory.workspace_id.is_(None),  # 시스템 공용
        ),
        PersonalCategory.deleted_at.is_(None),
    )
    if type_:
        stmt = stmt.where(PersonalCategory.type == type_)
    return list(
        db.scalars(stmt.order_by(PersonalCategory.is_system.desc(), PersonalCategory.id)).all()
    )


def _get(db: Session, workspace_id: int, category_id: int) -> PersonalCategory:
    """시스템 또는 동일 WS 분류만 허용 — 교차 WS 참조 차단."""
    category = db.scalar(
        select(PersonalCategory).where(
            PersonalCategory.id == category_id,
            or_(
                PersonalCategory.workspace_id == workspace_id,
                PersonalCategory.workspace_id.is_(None),
            ),
            PersonalCategory.deleted_at.is_(None),
        )
    )
    if not category:
        raise NotFoundError("분류를 찾을 수 없습니다")
    return category


def get_category(db: Session, workspace_id: int, category_id: int) -> PersonalCategory:
    return _get(db, workspace_id, category_id)


def create_category(db: Session, workspace_id: int, actor: User,
                    req: CategoryCreate) -> PersonalCategory:
    dup = db.scalar(
        select(PersonalCategory).where(
            or_(
                PersonalCategory.workspace_id == workspace_id,
                PersonalCategory.workspace_id.is_(None),
            ),
            PersonalCategory.name == req.name,
            PersonalCategory.type == req.type,
            PersonalCategory.deleted_at.is_(None),
        )
    )
    if dup:
        raise AppError(detail="동일 이름의 분류가 이미 있습니다", code="DUPLICATE", status_code=409)
    category = PersonalCategory(
        workspace_id=workspace_id, name=req.name, type=req.type,
        is_system=False, is_active=True,
    )
    db.add(category)
    db.flush()
    write_audit(
        db, "personal_category.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_category", entity_id=category.id,
        summary={"name": req.name, "type": req.type},
    )
    db.commit()
    db.refresh(category)
    return category


def update_category(db: Session, workspace_id: int, actor: User,
                    category_id: int, req: CategoryUpdate) -> PersonalCategory:
    """사용자 정의 분류만 수정 가능 — 시스템 분류는 보호."""
    category = _get(db, workspace_id, category_id)
    if category.is_system:
        raise AppError(detail="기본 분류는 변경할 수 없습니다", code="SYSTEM_CATEGORY", status_code=422)
    if category.workspace_id != workspace_id:
        raise NotFoundError("분류를 찾을 수 없습니다")

    # 사용 중인 분류의 비활성화는 허용하되 이름 변경도 자유 — 참조는 id로 유지되므로 안전
    data = req.model_dump(exclude_unset=True)
    for field in ("name", "is_active"):
        if data.get(field) is not None:
            setattr(category, field, data[field])
    db.add(category)
    write_audit(
        db, "personal_category.update", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_category", entity_id=category.id,
        summary={k: str(v) for k, v in data.items()},
    )
    db.commit()
    db.refresh(category)
    return category


def validate_category_for_txn(db: Session, workspace_id: int,
                              category_id: int, txn_type: str) -> PersonalCategory:
    """거래 등록용 검증 — 존재·활성·유형 일치 확인."""
    category = _get(db, workspace_id, category_id)
    if not category.is_active:
        raise AppError(detail="비활성화된 분류입니다", code="INACTIVE_CATEGORY", status_code=422)
    if category.type != txn_type:
        raise AppError(
            detail="분류 유형이 거래 유형과 일치하지 않습니다",
            code="CATEGORY_TYPE_MISMATCH",
            status_code=422,
        )
    return category


def category_in_use(db: Session, workspace_id: int, category_id: int) -> bool:
    return bool(db.scalar(
        select(func.count()).select_from(PersonalTransaction).where(
            PersonalTransaction.category_id == category_id,
            PersonalTransaction.workspace_id == workspace_id,
            PersonalTransaction.deleted_at.is_(None),
        )
    ))
