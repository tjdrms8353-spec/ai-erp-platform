"""업무 대상 식별 — 사용자가 언급한 거래처·상품·계좌·카테고리를 실제 데이터와 연결.

안전 원칙:
- 동명 후보가 여러 개면 임의로 첫 번째를 선택하지 않는다(후보 목록 반환).
- 사용자가 언급하지 않은 대상을 임의로 추가하지 않는다.
- 타 워크스페이스 데이터는 조회 자체가 불가능하다(workspace_id 강제).
- 정규화: 공백 제거 + 소문자화(영문) — 기존 매핑 단계의 단순 정규화와 일관되게 최소 적용.
"""
import re
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.b2b import Customer, Product
from app.db.models.b2c import PersonalAccount, PersonalCategory


def normalize_name(name: str) -> str:
    return re.sub(r"\s+", "", (name or "")).lower()


@dataclass
class EntityMatch:
    kind: str            # customer|product|account|category
    query: str           # 사용자가 언급한 원문 이름
    exact_id: int | None = None      # 정확히 하나로 확정된 경우에만 설정
    exact_name: str | None = None
    candidates: list[dict] = field(default_factory=list)  # 복수/유사 후보 — 임의 선택하지 않음

    @property
    def resolved(self) -> bool:
        return self.exact_id is not None

    @property
    def ambiguous(self) -> bool:
        return self.exact_id is None and len(self.candidates) > 1

    @property
    def missing(self) -> bool:
        return self.exact_id is None and not self.candidates


def _match_rows(rows, query: str, id_key: str, name_key: str, kind: str, extra_keys: tuple = ()) -> EntityMatch:
    """정확 일치(정규화 포함) → 유일하면 확정, 복수면 후보. 없으면 부분 일치 후보(최대 5개)."""
    norm_q = normalize_name(query)
    exact = [r for r in rows if normalize_name(getattr(r, name_key)) == norm_q]
    match = EntityMatch(kind=kind, query=query)

    def to_dict(r):
        d = {"id": getattr(r, id_key), "name": getattr(r, name_key)}
        for k in extra_keys:
            d[k] = getattr(r, k, None)
        return d

    if len(exact) == 1:
        match.exact_id = getattr(exact[0], id_key)
        match.exact_name = getattr(exact[0], name_key)
        return match
    if len(exact) > 1:
        # 동명 복수 — 첫 번째를 임의 선택하지 않고 후보로 반환
        match.candidates = [to_dict(r) for r in exact[:5]]
        return match
    partial = [r for r in rows if norm_q and norm_q in normalize_name(getattr(r, name_key))][:5]
    if len(partial) == 1:
        # 부분 일치가 유일하면 후보로 제시하되 자동 확정은 하지 않는다(사용자 의도 불확실)
        match.candidates = [to_dict(partial[0])]
    else:
        match.candidates = [to_dict(r) for r in partial]
    return match


def find_customers(db: Session, workspace_id: int, query: str) -> EntityMatch:
    rows = db.scalars(select(Customer).where(
        Customer.workspace_id == workspace_id, Customer.deleted_at.is_(None), Customer.is_active.is_(True)
    )).all()
    return _match_rows(rows, query, "id", "name", "customer", extra_keys=("biz_no", "relation"))


def find_products(db: Session, workspace_id: int, query: str) -> EntityMatch:
    rows = db.scalars(select(Product).where(
        Product.workspace_id == workspace_id, Product.deleted_at.is_(None), Product.is_active.is_(True)
    )).all()
    # 상품코드 정확 일치 우선
    norm_q = normalize_name(query)
    sku_exact = [p for p in rows if p.sku and normalize_name(p.sku) == norm_q]
    if len(sku_exact) == 1:
        return EntityMatch(kind="product", query=query, exact_id=sku_exact[0].id, exact_name=sku_exact[0].name)
    return _match_rows(rows, query, "id", "name", "product", extra_keys=("sku",))


def find_accounts(db: Session, workspace_id: int, query: str) -> EntityMatch:
    rows = db.scalars(select(PersonalAccount).where(
        PersonalAccount.workspace_id == workspace_id, PersonalAccount.deleted_at.is_(None),
        PersonalAccount.is_active.is_(True)
    )).all()
    return _match_rows(rows, query, "id", "name", "account", extra_keys=("type",))


def find_categories(db: Session, workspace_id: int, query: str) -> EntityMatch:
    rows = db.scalars(select(PersonalCategory).where(
        PersonalCategory.workspace_id == workspace_id, PersonalCategory.deleted_at.is_(None)
    )).all()
    return _match_rows(rows, query, "id", "name", "category", extra_keys=("type",))
