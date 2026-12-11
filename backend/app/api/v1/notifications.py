"""내부 알림 API — 현재 워크스페이스 멤버의 사용자별 알림 조회/읽음 처리."""
from datetime import date, timedelta

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import WsMembership
from app.core.exceptions import NotFoundError
from app.db.models.b2c.schedule import PersonalTodo, TodoStatus
from app.db.models.notification import Notification
from app.db.models.integration import utcnow_naive
from app.db.session import get_db

router = APIRouter(prefix="/notifications", tags=["notifications"])


def _row(n: Notification) -> dict:
    return {
        "id": n.id,
        "type": n.type,
        "title": n.title,
        "body": n.body,
        "link": n.link,
        "source_type": n.source_type,
        "source_id": n.source_id,
        "read_at": n.read_at.isoformat() if n.read_at else None,
        "created_at": n.created_at.isoformat() if n.created_at else None,
    }


def _generate_todo_notifications(db: Session, membership) -> None:
    """마감이 지났거나 오늘까지인 미완료 개인 할 일을 중복 없이 알림으로 생성."""
    today = date.today()
    rows = db.scalars(select(PersonalTodo).where(
        PersonalTodo.workspace_id == membership.workspace_id,
        PersonalTodo.status == TodoStatus.PENDING.value,
        PersonalTodo.due_date.is_not(None),
        PersonalTodo.due_date <= today,
    ).limit(20)).all()
    changed = False
    for todo in rows:
        exists = db.scalar(select(Notification.id).where(
            Notification.workspace_id == membership.workspace_id,
            Notification.user_id == membership.user_id,
            Notification.source_type == "personal_todo",
            Notification.source_id == todo.id,
        ))
        if exists:
            continue
        overdue = todo.due_date < today if todo.due_date else False
        db.add(Notification(
            workspace_id=membership.workspace_id,
            user_id=membership.user_id,
            type="todo_overdue" if overdue else "todo_due",
            title=("기한 지난 할 일" if overdue else "오늘 마감 할 일") + f": {todo.title}",
            body=f"마감일 {todo.due_date.isoformat()}" if todo.due_date else None,
            link="/app/personal/todos",
            source_type="personal_todo",
            source_id=todo.id,
        ))
        changed = True
    if changed:
        db.commit()


@router.get("")
def list_notifications(
    membership: WsMembership,
    db: Session = Depends(get_db),
    unread_only: bool = Query(False),
    limit: int = Query(20, ge=1, le=100),
):
    _generate_todo_notifications(db, membership)
    q = select(Notification).where(
        Notification.workspace_id == membership.workspace_id,
        Notification.user_id == membership.user_id,
    )
    if unread_only:
        q = q.where(Notification.read_at.is_(None))
    rows = db.scalars(q.order_by(Notification.created_at.desc()).limit(limit)).all()
    unread_count = db.scalar(select(Notification.id).where(
        Notification.workspace_id == membership.workspace_id,
        Notification.user_id == membership.user_id,
        Notification.read_at.is_(None),
    ).count()) if False else db.query(Notification).filter(
        Notification.workspace_id == membership.workspace_id,
        Notification.user_id == membership.user_id,
        Notification.read_at.is_(None),
    ).count()
    return {"items": [_row(n) for n in rows], "unread_count": unread_count}


@router.post("/{notification_id}/read")
def mark_read(notification_id: int, membership: WsMembership, db: Session = Depends(get_db)):
    row = db.scalar(select(Notification).where(
        Notification.id == notification_id,
        Notification.workspace_id == membership.workspace_id,
        Notification.user_id == membership.user_id,
    ))
    if not row:
        raise NotFoundError("알림을 찾을 수 없습니다")
    if row.read_at is None:
        row.read_at = utcnow_naive()
        db.commit()
    return _row(row)


@router.post("/read-all")
def mark_all_read(membership: WsMembership, db: Session = Depends(get_db)):
    rows = db.scalars(select(Notification).where(
        Notification.workspace_id == membership.workspace_id,
        Notification.user_id == membership.user_id,
        Notification.read_at.is_(None),
    )).all()
    now = utcnow_naive()
    for row in rows:
        row.read_at = now
    db.commit()
    return {"updated": len(rows)}
