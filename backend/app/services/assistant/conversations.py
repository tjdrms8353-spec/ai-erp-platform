"""AI 업무 비서 대화 관리 서비스.

- 대화 소유자만 접근(같은 기업 워크스페이스라도 자동 공유하지 않음)
- workspace_id는 서버 인증 문맥에서만 결정
- 사용자 메시지는 role=user로 강제 — system/tool 역할 임의 생성 불가
"""
from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ForbiddenError, NotFoundError, ValidationAppError
from app.db.models.assistant import AssistantConversation, AssistantMessage
from app.db.models.core import User
from app.db.models.core.mixins import _utcnow
from app.schemas.assistant import ConversationCreate, ConversationUpdate, MessageCreate


def _owned_conversation(db: Session, workspace_id: int, user_id: int, conversation_id: int) -> AssistantConversation:
    conv = db.scalar(select(AssistantConversation).where(
        AssistantConversation.id == conversation_id,
        AssistantConversation.workspace_id == workspace_id,
        AssistantConversation.deleted_at.is_(None),
    ))
    if conv is None:
        raise NotFoundError("대화를 찾을 수 없습니다")
    if conv.user_id != user_id:
        raise ForbiddenError("다른 사용자의 대화에는 접근할 수 없습니다")
    return conv


def create_conversation(db: Session, workspace_id: int, user: User, req: ConversationCreate) -> AssistantConversation:
    title = (req.title or "새 AI 비서 대화").strip() or "새 AI 비서 대화"
    conv = AssistantConversation(workspace_id=workspace_id, user_id=user.id, title=title[:200], status="active")
    db.add(conv)
    db.commit()
    db.refresh(conv)
    return conv


def list_conversations(db: Session, workspace_id: int, user_id: int, page: int, size: int, include_archived: bool):
    stmt = select(AssistantConversation).where(
        AssistantConversation.workspace_id == workspace_id,
        AssistantConversation.user_id == user_id,
        AssistantConversation.deleted_at.is_(None),
    )
    if not include_archived:
        stmt = stmt.where(AssistantConversation.status == "active")
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.order_by(AssistantConversation.last_message_at.is_(None).asc(), AssistantConversation.last_message_at.desc(), AssistantConversation.id.desc())
                       .offset((page - 1) * size).limit(size)).all()
    return items, total


def get_conversation(db: Session, workspace_id: int, user_id: int, conversation_id: int) -> AssistantConversation:
    return _owned_conversation(db, workspace_id, user_id, conversation_id)


def update_conversation(db: Session, workspace_id: int, user_id: int, conversation_id: int, req: ConversationUpdate) -> AssistantConversation:
    conv = _owned_conversation(db, workspace_id, user_id, conversation_id)
    if req.title is not None:
        conv.title = req.title.strip()[:200]
    if req.status is not None:
        conv.status = req.status
    db.commit()
    db.refresh(conv)
    return conv


def archive_conversation(db: Session, workspace_id: int, user_id: int, conversation_id: int) -> AssistantConversation:
    conv = _owned_conversation(db, workspace_id, user_id, conversation_id)
    conv.status = "archived"
    db.commit()
    db.refresh(conv)
    return conv


def add_user_message(db: Session, workspace_id: int, user: User, conversation_id: int, req: MessageCreate) -> AssistantMessage:
    conv = _owned_conversation(db, workspace_id, user.id, conversation_id)
    if conv.status != "active":
        raise ValidationAppError("보관된 대화에는 메시지를 추가할 수 없습니다. 대화를 다시 활성화해주세요")
    content = req.content.strip()
    if not content:
        raise ValidationAppError("메시지 내용이 비어 있습니다")
    now: datetime = _utcnow()
    msg = AssistantMessage(
        conversation_id=conv.id,
        workspace_id=workspace_id,
        user_id=user.id,
        role="user",
        content=content[:4000],
        status="completed",
    )
    conv.last_message_at = now
    db.add(msg)
    db.commit()
    db.refresh(msg)
    return msg


def list_messages(db: Session, workspace_id: int, user_id: int, conversation_id: int, page: int, size: int):
    conv = _owned_conversation(db, workspace_id, user_id, conversation_id)
    stmt = select(AssistantMessage).where(
        AssistantMessage.conversation_id == conv.id,
        AssistantMessage.workspace_id == workspace_id,
        AssistantMessage.deleted_at.is_(None),
    )
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(stmt.order_by(AssistantMessage.created_at.asc(), AssistantMessage.id.asc())
                       .offset((page - 1) * size).limit(size)).all()
    return items, total


def validate_conversation_reference(db: Session, workspace_id: int, user_id: int, conversation_id: int | None, message_id: int | None):
    """도구 실행 이력이 다른 사용자/워크스페이스 대화를 참조하지 못하게 검증."""
    if conversation_id is None:
        if message_id is not None:
            raise ValidationAppError("conversation_id 없이 message_id를 연결할 수 없습니다")
        return None, None
    conv = _owned_conversation(db, workspace_id, user_id, conversation_id)
    msg = None
    if message_id is not None:
        msg = db.scalar(select(AssistantMessage).where(
            AssistantMessage.id == message_id,
            AssistantMessage.conversation_id == conv.id,
            AssistantMessage.workspace_id == workspace_id,
            AssistantMessage.deleted_at.is_(None),
        ))
        if msg is None:
            raise NotFoundError("메시지를 찾을 수 없습니다")
    return conv, msg
