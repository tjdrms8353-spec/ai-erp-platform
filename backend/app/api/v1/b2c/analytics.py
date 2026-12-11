"""개인 소비 분석 집계 API — /analytics (PERSONAL 전용)."""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_module
from app.db.models.core import Membership
from app.db.session import get_db
from app.schemas.b2c import CategorySpend, MonthlyTrend, PeriodSummary
from app.services.b2c import analytics as svc

router = APIRouter(prefix="/analytics", tags=["personal-analytics"])

CanRead = require_module("transactions")


@router.get("/summary", response_model=PeriodSummary)
def summary(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
):
    """기간별 수입·지출·순수입 합계 — 데이터 없으면 0."""
    return svc.period_summary(db, membership.workspace_id, from_, to)


@router.get("/monthly", response_model=list[MonthlyTrend])
def monthly(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    months: int = Query(6, ge=1, le=24),
):
    """월별 수입·지출 추이."""
    return svc.monthly_trend(db, membership.workspace_id, months)


@router.get("/by-category", response_model=list[CategorySpend])
def by_category(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    type: str = Query("expense", pattern="^(income|expense)$"),
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
):
    """카테고리별 합계 + 비율."""
    return svc.category_spending(db, membership.workspace_id, from_, to, type)
