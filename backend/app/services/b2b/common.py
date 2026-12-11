"""B2B 서비스 공통 헬퍼 — 페이지네이션, 소프트 삭제 필터."""
from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session


def paginate(db: Session, stmt: Select, page: int, size: int):
    """(items, total) 반환. page는 1부터 시작."""
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.offset((page - 1) * size).limit(size)).all()
    return list(items), total


def apply_updates(obj, data: dict) -> dict:
    """None이 아닌 필드만 적용하고 변경 내역을 반환한다(감사 요약용)."""
    changes = {}
    for key, value in data.items():
        if value is not None and hasattr(obj, key):
            # 감사 요약은 JSON 직렬화되므로 Decimal/date 등은 문자열로 보존
            changes[key] = value if isinstance(value, (str, int, float, bool)) else str(value)
            setattr(obj, key, value)
    return changes
