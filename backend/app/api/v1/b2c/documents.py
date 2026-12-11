"""개인 문서함 API — /documents (PERSONAL 전용, 메타데이터).

실제 파일 업로드는 4단계 공통 파일 API와 연결 — 현재는 메타데이터만 관리.
"""
from datetime import date

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from app.schemas.b2b import Page
from app.schemas.b2c import PersonalDocCreate, PersonalDocResponse, PersonalDocUpdate
from app.services.b2c import documents as svc

router = APIRouter(prefix="/documents", tags=["personal-documents"])

CanRead = require_module("documents")
CanWrite = require_module("documents", MemberRole.MEMBER)


@router.get("", response_model=Page[PersonalDocResponse])
def list_documents(
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
    page: int = Query(1, ge=1),
    size: int = Query(50, ge=1, le=200),
    doc_category: str | None = None,
    tag: str | None = None,
    from_: date | None = Query(None, alias="from"),
    to: date | None = None,
):
    """문서 목록 — 유형·태그·문서날짜 필터."""
    items, total = svc.list_documents(
        db, membership.workspace_id, page, size, doc_category, tag, from_, to
    )
    return Page(items=items, total=total, page=page, size=size)


@router.post("", response_model=PersonalDocResponse, status_code=201)
def create_document(
    req: PersonalDocCreate,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.create_document(db, membership.workspace_id, current_user, req)


@router.get("/{doc_id}", response_model=PersonalDocResponse)
def get_document(
    doc_id: int,
    membership: Membership = Depends(CanRead),
    db: Session = Depends(get_db),
):
    return svc.get_document(db, membership.workspace_id, doc_id)


@router.patch("/{doc_id}", response_model=PersonalDocResponse)
def update_document(
    req: PersonalDocUpdate,
    doc_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    return svc.update_document(db, membership.workspace_id, current_user, doc_id, req)


@router.delete("/{doc_id}", status_code=204)
def delete_document(
    doc_id: int,
    current_user: CurrentUser,
    membership: Membership = Depends(CanWrite),
    db: Session = Depends(get_db),
):
    svc.delete_document(db, membership.workspace_id, current_user, doc_id)
