"""개인 할 일 API — /todos (PERSONAL 전용)."""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import Page
from app.schemas.b2c import TodoCreate, TodoResponse, TodoUpdate
from app.services.b2c import schedules as svc

router = APIRouter(prefix="/todos", tags=["personal-todos"])

CanRead = require_module("todos")
CanWrite = require_module("todos", MemberRole.MEMBER)


@router.get("", response_model=Page[TodoResponse])
def list_todos(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    status: str | None = Query(None, pattern="^(pending|done)$"),
    due_from: date | None = None,
    due_to: date | None = None,
):
    """할 일 목록 — status=pending이면 미완료만, 마감일 범위 필터."""
    items, total = svc.list_todos(db, membership.workspace_id, page, size, status, due_from, due_to)
    return Page(items=items, total=total, page=page, size=size)


@router.post("", response_model=TodoResponse, status_code=201)
def create_todo(
    req: TodoCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.create_todo(db, membership.workspace_id, current_user, req)


@router.get("/{todo_id}", response_model=TodoResponse)
def get_todo(
    todo_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return svc.get_todo(db, membership.workspace_id, todo_id)


@router.patch("/{todo_id}", response_model=TodoResponse)
def update_todo(
    req: TodoUpdate,
    todo_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.update_todo(db, membership.workspace_id, current_user, todo_id, req)


@router.post("/{todo_id}/complete", response_model=TodoResponse)
def complete_todo(
    todo_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """완료 처리 — status=done + completed_at 기록."""
    return svc.complete_todo(db, membership.workspace_id, current_user, todo_id, done=True)


@router.post("/{todo_id}/reopen", response_model=TodoResponse)
def reopen_todo(
    todo_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    """완료 취소 — status=pending + completed_at 해제."""
    return svc.complete_todo(db, membership.workspace_id, current_user, todo_id, done=False)


@router.delete("/{todo_id}", status_code=204)
def delete_todo(
    todo_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    svc.delete_todo(db, membership.workspace_id, current_user, todo_id)
