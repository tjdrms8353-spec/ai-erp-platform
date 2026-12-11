"""개인 소비 분석 집계 — 기간별 수입/지출/순수입, 월별 추이, 카테고리별 지출.

날짜 정책: txn_date는 사용자 입력 달력 날짜(KST 기준)를 그대로 집계 — tz 변환 없음.
취소(soft delete) 거래는 모든 집계에서 제외. 데이터 없으면 0·빈 배열 반환.
"""
from datetime import date
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.db.models.b2c import PersonalCategory, PersonalTransaction, TransactionType


def _base(db, workspace_id, from_date, to_date):
    stmt = select(PersonalTransaction).where(
        PersonalTransaction.workspace_id == workspace_id,
        PersonalTransaction.deleted_at.is_(None),
    )
    if from_date:
        stmt = stmt.where(PersonalTransaction.txn_date >= from_date)
    if to_date:
        stmt = stmt.where(PersonalTransaction.txn_date <= to_date)
    return stmt


def period_summary(db: Session, workspace_id: int,
                   from_date: date | None = None, to_date: date | None = None) -> dict:
    income = Decimal("0")
    expense = Decimal("0")
    for txn in db.scalars(_base(db, workspace_id, from_date, to_date)).all():
        if txn.type == TransactionType.INCOME.value:
            income += txn.amount
        else:
            expense += txn.amount
    return {"income_total": income, "expense_total": expense, "net_income": income - expense}


def monthly_trend(db: Session, workspace_id: int, months: int = 6) -> list[dict]:
    """월별 수입·지출 추이 — 최근 N개월, 데이터 있는 월만 반환."""
    # extract(year/month) 사용 — strftime는 SQLite 전용이라 TiDB 호환 위해 표준 함수 사용
    rows = db.execute(
        select(
            func.extract("year", PersonalTransaction.txn_date).label("yr"),
            func.extract("month", PersonalTransaction.txn_date).label("mo"),
            PersonalTransaction.type,
            func.sum(PersonalTransaction.amount).label("total"),
        )
        .where(
            PersonalTransaction.workspace_id == workspace_id,
            PersonalTransaction.deleted_at.is_(None),
        )
        .group_by("yr", "mo", PersonalTransaction.type)
        .order_by("yr", "mo")
    ).all()
    trend: dict[str, dict] = {}
    for yr, mo, type_, total in rows:
        key_m = f"{int(yr):04d}-{int(mo):02d}"
        trend.setdefault(key_m, {"month": key_m, "income": Decimal("0"), "expense": Decimal("0")})
        key = "income" if type_ == TransactionType.INCOME.value else "expense"
        trend[key_m][key] = total
    return sorted(trend.values(), key=lambda x: x["month"])[-months:]


def category_spending(db: Session, workspace_id: int,
                      from_date: date | None = None, to_date: date | None = None,
                      type_: str = "expense") -> list[dict]:
    """카테고리별 합계 + 비율 — 지출 기본, 미분류는 '미분류'로 표시."""
    stmt = (
        select(
            PersonalTransaction.category_id,
            PersonalCategory.name,
            func.sum(PersonalTransaction.amount).label("total"),
        )
        .join(
            PersonalCategory,
            PersonalTransaction.category_id == PersonalCategory.id,
            isouter=True,
        )
        .where(
            PersonalTransaction.workspace_id == workspace_id,
            PersonalTransaction.deleted_at.is_(None),
            PersonalTransaction.type == type_,
        )
        .group_by(PersonalTransaction.category_id, PersonalCategory.name)
        .order_by(func.sum(PersonalTransaction.amount).desc())
    )
    if from_date:
        stmt = stmt.where(PersonalTransaction.txn_date >= from_date)
    if to_date:
        stmt = stmt.where(PersonalTransaction.txn_date <= to_date)
    rows = db.execute(stmt).all()

    grand = sum(r.total for r in rows) or Decimal("1")
    return [
        {
            "category_id": r.category_id,
            "category_name": r.name or "미분류",
            "total": r.total,
            "ratio": float(r.total / grand),
        }
        for r in rows
    ]
