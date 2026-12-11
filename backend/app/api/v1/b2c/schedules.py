"""개인 일정 API — /schedules (PERSONAL 전용)."""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import Page
from app.schemas.b2c import ScheduleCreate, ScheduleResponse, ScheduleUpdate
from app.services.b2c import schedules as svc

router = APIRouter(prefix="/schedules", tags=["personal-schedules"])

CanRead = require_module("schedules")
CanWrite = require_module("schedules", MemberRole.MEMBER)


@router.get("", response_model=Page[ScheduleResponse])
def list_schedules(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    from_: datetime | None = Query(None, alias="from"),
    to: datetime | None = None,
):
    """기간 겹침 조회 — 일정이 조회 기간과 겹치면 반환."""
    items, total = svc.list_schedules(db, membership.workspace_id, page, size, from_, to)
    return Page(items=items, total=total, page=page, size=size)


@router.post("", response_model=ScheduleResponse, status_code=201)
def create_schedule(
    req: ScheduleCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.create_schedule(db, membership.workspace_id, current_user, req)


@router.get("/{schedule_id}", response_model=ScheduleResponse)
def get_schedule(
    schedule_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return svc.get_schedule(db, membership.workspace_id, schedule_id)


@router.patch("/{schedule_id}", response_model=ScheduleResponse)
def update_schedule(
    req: ScheduleUpdate,
    schedule_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.update_schedule(db, membership.workspace_id, current_user, schedule_id, req)


@router.delete("/{schedule_id}", status_code=204)
def delete_schedule(
    schedule_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    svc.delete_schedule(db, membership.workspace_id, current_user, schedule_id)
