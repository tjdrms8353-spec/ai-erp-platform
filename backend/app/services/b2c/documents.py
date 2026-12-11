"""개인 문서함 서비스 — 메타데이터 CRUD.

file_id는 4단계 공통 파일 업로드(uploaded_files) 구현 후 연결 — 현재는 메타데이터만 관리.
"""
import json
from datetime import date, datetime, timezone

from sqlalchemy import String, or_, select
from sqlalchemy.orm import Session

from app.core.audit import write_audit
from app.core.exceptions import NotFoundError
from app.db.models.b2c import PersonalDocument
from app.db.models.core import User
from app.schemas.b2c import PersonalDocCreate, PersonalDocUpdate
from app.services.b2b.common import apply_updates, paginate


def _utcnow() -> datetime:
    return datetime.now(timezone.utc).replace(tzinfo=None)


def _get(db: Session, workspace_id: int, doc_id: int) -> PersonalDocument:
    obj = db.scalar(
        select(PersonalDocument).where(
            PersonalDocument.id == doc_id,
            PersonalDocument.workspace_id == workspace_id,
            PersonalDocument.deleted_at.is_(None),
        )
    )
    if not obj:
        raise NotFoundError("문서를 찾을 수 없습니다")
    return obj


def list_documents(db: Session, workspace_id: int, page: int, size: int,
                   doc_category: str | None = None, tag: str | None = None,
                   from_date: date | None = None, to_date: date | None = None):
    stmt = select(PersonalDocument).where(
        PersonalDocument.workspace_id == workspace_id,
        PersonalDocument.deleted_at.is_(None),
    )
    if doc_category:
        stmt = stmt.where(PersonalDocument.doc_category == doc_category)
    if tag:
        # tags는 JSON 배열 — 한글은 \uXXXX로 이스케이프 저장되므로 원문+이스케이프 둘 다 매칭
        escaped = json.dumps(tag, ensure_ascii=True)[1:-1]
        stmt = stmt.where(
            or_(
                PersonalDocument.tags.cast(String).like(f'%"{tag}"%'),
                PersonalDocument.tags.cast(String).like(f'%"{escaped}"%'),
            )
        )
    if from_date:
        stmt = stmt.where(PersonalDocument.doc_date >= from_date)
    if to_date:
        stmt = stmt.where(PersonalDocument.doc_date <= to_date)
    stmt = stmt.order_by(PersonalDocument.id.desc())
    return paginate(db, stmt, page, size)


def get_document(db: Session, workspace_id: int, doc_id: int) -> PersonalDocument:
    return _get(db, workspace_id, doc_id)


def _validate_file_link(db: Session, workspace_id: int, file_id: int) -> None:
    """파일 연결 검증 — 동일 워크스페이스·미삭제·존재 파일만 허용."""
    from sqlalchemy import select

    from app.core.exceptions import AppError
    from app.db.models.files import UploadedFile

    file = db.scalar(
        select(UploadedFile).where(
            UploadedFile.id == file_id,
            UploadedFile.deleted_at.is_(None),
        )
    )
    if file is None:
        raise AppError(detail="연결할 파일이 존재하지 않습니다", code="FILE_NOT_FOUND", status_code=422)
    if file.workspace_id != workspace_id:
        raise AppError(detail="다른 워크스페이스의 파일은 연결할 수 없습니다", code="CROSS_WORKSPACE_FILE", status_code=403)



def create_document(db: Session, workspace_id: int, actor: User,
                    req: PersonalDocCreate) -> PersonalDocument:
    if req.file_id is not None:
        _validate_file_link(db, workspace_id, req.file_id)
    obj = PersonalDocument(workspace_id=workspace_id, **req.model_dump())
    db.add(obj)
    db.flush()
    write_audit(
        db, "personal_document.create", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_document", entity_id=obj.id, summary={"title": req.title},
    )
    db.commit()
    db.refresh(obj)
    return obj


def update_document(db: Session, workspace_id: int, actor: User,
                    doc_id: int, req: PersonalDocUpdate) -> PersonalDocument:
    obj = _get(db, workspace_id, doc_id)
    updates = req.model_dump(exclude_unset=True)
    unlink = False
    if "file_id" in updates:
        if updates["file_id"] is not None:
            _validate_file_link(db, workspace_id, updates["file_id"])
        else:
            unlink = True  # 명시적 null은 연결 해제 — apply_updates는 None을 건너뛰므로 별도 처리
    changes = apply_updates(obj, updates)
    if unlink and obj.file_id is not None:
        changes["file_id"] = "cleared"
        obj.file_id = None
    db.add(obj)
    write_audit(
        db, "personal_document.update", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_document", entity_id=obj.id,
        summary={k: str(v) for k, v in changes.items()},
    )
    db.commit()
    db.refresh(obj)
    return obj


def delete_document(db: Session, workspace_id: int, actor: User, doc_id: int) -> None:
    """소프트 삭제 — 연결 파일은 file_id 참조만 끊고 파일 자체는 유지(4단계 연동)."""
    obj = _get(db, workspace_id, doc_id)
    obj.deleted_at = _utcnow()
    db.add(obj)
    write_audit(
        db, "personal_document.delete", workspace_id=workspace_id, user_id=actor.id,
        entity_type="personal_document", entity_id=obj.id,
    )
    db.commit()
