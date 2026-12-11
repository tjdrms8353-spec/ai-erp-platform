"""개인 일정·할 일 서비스 — 단순 CRUD (반복 일정·외부 캘린더 연동은 후속 확장).

시간 정책: start_at/end_at은 naive UTC로 저장(기존 TimestampMixin 정책 동일).
클라이언트는 KST 기준 시각을 UTC로 변환해 전달 — 서버는 범위 비교만 수행.
"""
from datetime import date, datetime, timezone

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import NotFoundError, ValidationAppError
from app.db.models.b2c import PersonalSchedule, PersonalTodo, TodoStatus
from app.db.models.core import User
from app.schemas.b2c import ScheduleCreate, ScheduleUpdate, TodoCreate, TodoUpdate
from app.services.b2b.common import apply_updates, paginate


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _get_schedule(db: Session, workspace_id: int, schedule_id: int) -> PersonalSchedule:
    obj = db.scalar(
        select(PersonalSchedule).where(
            PersonalSchedule.id == schedule_id,
            PersonalSchedule.workspace_id == workspace_id,
            PersonalSchedule.deleted_at.is_(None),
        )
    )
    if not obj:
        raise NotFoundError("일정을 찾을 수 없습니다")
    return obj


def _validate_times(start_at, end_at) -> None:
    if start_at and end_at and end_at < start_at:
        raise ValidationAppError("종료 시간은 시작 시간 이후여야 합니다")


def list_schedules(db: Session, workspace_id: int, page: int, size: int,
                   from_dt: datetime | None = None, to_dt: datetime | None = None):
    """기간 겹침 조회: start_at <= to AND (end_at IS NULL OR end_at >= from)."""
    stmt = select(PersonalSchedule).where(
        PersonalSchedule.workspace_id == workspace_id,
        PersonalSchedule.deleted_at.is_(None),
    )
    if to_dt:
        stmt = stmt.where(PersonalSchedule.start_at <= to_dt)
    if from_dt:
        stmt = stmt.where(
            or_(PersonalSchedule.end_at.is_(None), PersonalSchedule.end_at >= from_dt)
        )
    stmt = stmt.order_by(PersonalSchedule.start_at, PersonalSchedule.id)
    return paginate(db, stmt, page, size)


def get_schedule(db: Session, workspace_id: int, schedule_id: int) -> PersonalSchedule:
    return _get_schedule(db, workspace_id, schedule_id)


def create_schedule(db: Session, workspace_id: int, actor: User,
                    req: ScheduleCreate) -> PersonalSchedule:
    _validate_times(req.start_at, req.end_at)
    obj = PersonalSchedule(workspace_id=workspace_id, **req.model_dump())
    db.add(obj)
    db.flush()
    write_audit(
        db, "personal_schedule.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_schedule", entity_id=obj.id, summary={"title": req.title},
    )
    db.commit()
    db.refresh(obj)
    return obj


def update_schedule(db: Session, workspace_id: int, actor: User,
                    schedule_id: int, req: ScheduleUpdate) -> PersonalSchedule:
    obj = _get_schedule(db, workspace_id, schedule_id)
    data = req.model_dump(exclude_unset=True)
    new_start = data.get("start_at") or obj.start_at
    new_end = data.get("end_at") if "end_at" in data else obj.end_at
    _validate_times(new_start, new_end)
    changes = apply_updates(obj, data)
    db.add(obj)
    write_audit(
        db, "personal_schedule.update", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_schedule", entity_id=obj.id,
        summary={k: str(v) for k, v in changes.items()},
    )
    db.commit()
    db.refresh(obj)
    return obj


def delete_schedule(db: Session, workspace_id: int, actor: User, schedule_id: int) -> None:
    obj = _get_schedule(db, workspace_id, schedule_id)
    obj.deleted_at = _utcnow()
    db.add(obj)
    write_audit(
        db, "personal_schedule.delete", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_schedule", entity_id=obj.id,
    )
    db.commit()


# ── 할 일 ─────────────────────────────────────────────

def _get_todo(db: Session, workspace_id: int, todo_id: int) -> PersonalTodo:
    obj = db.scalar(
        select(PersonalTodo).where(
            PersonalTodo.id == todo_id,
            PersonalTodo.workspace_id == workspace_id,
            PersonalTodo.deleted_at.is_(None),
        )
    )
    if not obj:
        raise NotFoundError("할 일을 찾을 수 없습니다")
    return obj


def list_todos(db: Session, workspace_id: int, page: int, size: int,
               status: str | None = None, due_from: date | None = None,
               due_to: date | None = None):
    stmt = select(PersonalTodo).where(
        PersonalTodo.workspace_id == workspace_id,
        PersonalTodo.deleted_at.is_(None),
    )
    if status:
        stmt = stmt.where(PersonalTodo.status == status)
    if due_from:
        stmt = stmt.where(PersonalTodo.due_date >= due_from)
    if due_to:
        stmt = stmt.where(PersonalTodo.due_date <= due_to)
    stmt = stmt.order_by(
        PersonalTodo.due_date.is_(None), PersonalTodo.due_date, PersonalTodo.id
    )
    return paginate(db, stmt, page, size)


def get_todo(db: Session, workspace_id: int, todo_id: int) -> PersonalTodo:
    return _get_todo(db, workspace_id, todo_id)


def create_todo(db: Session, workspace_id: int, actor: User, req: TodoCreate) -> PersonalTodo:
    obj = PersonalTodo(
        workspace_id=workspace_id, status=TodoStatus.PENDING.value, **req.model_dump()
    )
    db.add(obj)
    db.flush()
    write_audit(
        db, "personal_todo.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_todo", entity_id=obj.id, summary={"title": req.title},
    )
    db.commit()
    db.refresh(obj)
    return obj


def update_todo(db: Session, workspace_id: int, actor: User,
                todo_id: int, req: TodoUpdate) -> PersonalTodo:
    obj = _get_todo(db, workspace_id, todo_id)
    changes = apply_updates(obj, req.model_dump(exclude_unset=True))
    db.add(obj)
    write_audit(
        db, "personal_todo.update", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_todo", entity_id=obj.id,
        summary={k: str(v) for k, v in changes.items()},
    )
    db.commit()
    db.refresh(obj)
    return obj


def complete_todo(db: Session, workspace_id: int, actor: User,
                  todo_id: int, done: bool) -> PersonalTodo:
    """완료 처리/취소 — done 시 status=done+completed_at, 취소 시 pending+completed_at 해제."""
    obj = _get_todo(db, workspace_id, todo_id)
    obj.status = TodoStatus.DONE.value if done else TodoStatus.PENDING.value
    obj.completed_at = _utcnow() if done else None
    db.add(obj)
    write_audit(
        db, "personal_todo.complete" if done else "personal_todo.reopen",
        workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_todo", entity_id=obj.id,
    )
    db.commit()
    db.refresh(obj)
    return obj


def delete_todo(db: Session, workspace_id: int, actor: User, todo_id: int) -> None:
    obj = _get_todo(db, workspace_id, todo_id)
    obj.deleted_at = _utcnow()
    db.add(obj)
    write_audit(
        db, "personal_todo.delete", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_todo", entity_id=obj.id,
    )
    db.commit()
