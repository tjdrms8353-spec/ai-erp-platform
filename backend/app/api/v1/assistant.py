"""AI 업무 비서 API — 대화 관리와 read-only 조회 도구.

자연어 의도 분류/답변 생성은 5단계-3에서 추가한다. 이 단계에서는
사용자가 허용 목록의 도구를 명시적으로 실행하는 조회 기능만 제공한다.
"""
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import CurrentUser, require_module
from app.core.exceptions import ValidationAppError, NotFoundError
from app.db.models.assistant import AssistantMessage, AssistantToolRun
from app.db.models.core import MemberRole, Membership
from app.db.session import get_db
from pydantic import BaseModel

from app.schemas.assistant import (
    AssistantProviderStatus,
    ProposalApproveRequest,
    ProposalCreateRequest,
    ProposalEditRequest,
    ProposalExecuteRequest,
    ProposalRejectRequest,
    ProposalResponse,
    ExecutionResponse,
    WriteToolSpecResponse,
    ConversationCreate,
    ConversationResponse,
    ConversationUpdate,
    MessageCreate,
    MessageResponse,
    Page,
    ToolExecuteRequest,
    ToolExecuteResponse,
    ToolRunResponse,
    ToolSpecResponse,
)
from app.db.models.core import ModuleSetting
from app.services.assistant import chat as chat_service
from app.services.assistant import execution as execution_service
from app.services.assistant import proposals as proposal_service
from app.services.assistant.write_tools import spec_for_ws
from app.services.assistant import conversations as conversation_service
from app.services.assistant.llm import provider_status
from app.services.assistant.tools import execute_tool, public_tool_specs

router = APIRouter(prefix="/assistant", tags=["assistant"])
AssistantMembership = Annotated[Membership, Depends(require_module("ai_assistant", MemberRole.VIEWER))]


@router.get("/provider/status", response_model=AssistantProviderStatus)
def get_provider_status(membership: AssistantMembership):
    """AI 비서 Provider 상태 — 실제 추론은 수행하지 않는다."""
    return provider_status()


@router.get("/tools", response_model=list[ToolSpecResponse])
def list_tools(membership: AssistantMembership, db: Session = Depends(get_db)):
    """현재 워크스페이스 유형과 활성 모듈에 맞는 읽기 전용 도구 목록."""
    return public_tool_specs(db, membership)


@router.post("/tools/execute", response_model=ToolExecuteResponse)
def execute_readonly_tool(
    req: ToolExecuteRequest,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """서버 고정 read-only 도구 실행.

    사용자가 SQL/테이블/함수/URL/workspace_id를 입력으로 지정할 수 없고,
    대화/메시지 연결도 현재 사용자 소유 대화만 허용한다.
    """
    conversation_service.validate_conversation_reference(
        db, membership.workspace_id, current_user.id, req.conversation_id, req.message_id
    )
    run, result = execute_tool(
        db, membership, current_user, req.tool_code, req.input,
        conversation_id=req.conversation_id, message_id=req.message_id,
    )
    return ToolExecuteResponse(run=run, result=result)


@router.get("/tool-runs", response_model=Page[ToolRunResponse])
def list_tool_runs(
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    conversation_id: int | None = Query(default=None),
):
    """현재 사용자의 도구 실행 감사 이력 — 다른 사용자 이력은 조회하지 않는다.

    conversation_id를 지정하면 해당 대화의 실행 이력만 반환한다(조회 결과 시각화용).
    대화는 사용자 소유만 접근 가능하므로 동일한 격리가 적용된다.
    """
    stmt = select(AssistantToolRun).where(
        AssistantToolRun.workspace_id == membership.workspace_id,
        AssistantToolRun.user_id == current_user.id,
    )
    if conversation_id is not None:
        stmt = stmt.where(AssistantToolRun.conversation_id == conversation_id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    items = db.scalars(
        stmt.order_by(AssistantToolRun.executed_at.desc(), AssistantToolRun.id.desc())
        .offset((page - 1) * size).limit(size)
    ).all()
    return Page[ToolRunResponse](items=items, total=total, page=page, size=size)


@router.post("/conversations", response_model=ConversationResponse, status_code=201)
def create_conversation(
    req: ConversationCreate,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    return conversation_service.create_conversation(db, membership.workspace_id, current_user, req)


@router.get("/conversations", response_model=Page[ConversationResponse])
def list_conversations(
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    include_archived: bool = Query(default=False),
):
    items, total = conversation_service.list_conversations(
        db, membership.workspace_id, current_user.id, page, size, include_archived
    )
    return Page[ConversationResponse](items=items, total=total, page=page, size=size)


@router.get("/conversations/{conversation_id}", response_model=ConversationResponse)
def get_conversation(
    conversation_id: int,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    return conversation_service.get_conversation(db, membership.workspace_id, current_user.id, conversation_id)


@router.patch("/conversations/{conversation_id}", response_model=ConversationResponse)
def update_conversation(
    conversation_id: int,
    req: ConversationUpdate,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    return conversation_service.update_conversation(db, membership.workspace_id, current_user.id, conversation_id, req)


@router.post("/conversations/{conversation_id}/archive", response_model=ConversationResponse)
def archive_conversation(
    conversation_id: int,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    return conversation_service.archive_conversation(db, membership.workspace_id, current_user.id, conversation_id)


@router.post("/conversations/{conversation_id}/messages", response_model=MessageResponse, status_code=201)
def add_message(
    conversation_id: int,
    req: MessageCreate,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    return conversation_service.add_user_message(db, membership.workspace_id, current_user, conversation_id, req)


@router.get("/conversations/{conversation_id}/messages", response_model=Page[MessageResponse])
def list_messages(
    conversation_id: int,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=50, ge=1, le=100),
):
    items, total = conversation_service.list_messages(
        db, membership.workspace_id, current_user.id, conversation_id, page, size
    )
    return Page[MessageResponse](items=items, total=total, page=page, size=size)


class AskResponse(BaseModel):
    user_message: MessageResponse
    assistant_message: MessageResponse


@router.post("/conversations/{conversation_id}/ask", response_model=AskResponse, status_code=201)
def ask_question(
    conversation_id: int,
    req: MessageCreate,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """자연어 질문 접수 — 사용자 메시지 저장 후 assistant 응답을 비동기로 생성한다.

    응답 메시지는 pending으로 시작하며 상태는 messages 목록으로 조회한다.
    실제 처리 시점에 권한·모듈이 다시 검증된다.
    """
    if current_user.is_demo:
        from sqlalchemy import func, select as sa_select
        from app.db.models.assistant import AssistantMessage
        from app.services.demo import DEMO_MAX_AI_CALLS, _err
        cnt = db.scalar(sa_select(func.count(AssistantMessage.id)).where(
            AssistantMessage.workspace_id == membership.workspace_id,
            AssistantMessage.role == "user")) or 0
        if cnt >= DEMO_MAX_AI_CALLS:
            raise _err(
                f"데모 체험에서는 AI 비서를 최대 {DEMO_MAX_AI_CALLS}회까지 사용할 수 있습니다. 회원가입하면 제한 없이 사용할 수 있습니다",
                "DEMO_AI_LIMIT", 429)
    conv = conversation_service.get_conversation(db, membership.workspace_id, current_user.id, conversation_id)
    if conv.status != "active":
        raise ValidationAppError("보관된 대화에는 질문할 수 없습니다. 대화를 다시 활성화해주세요")
    user_msg = conversation_service.add_user_message(db, membership.workspace_id, current_user, conversation_id, req)
    assistant_msg = chat_service.submit_question(db, membership, current_user, conv, user_msg.content)
    return AskResponse(user_message=user_msg, assistant_message=assistant_msg)


@router.post("/conversations/{conversation_id}/messages/{message_id}/retry", response_model=MessageResponse)
def retry_message(
    conversation_id: int,
    message_id: int,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """실패·중단된 assistant 응답의 안전한 재시도 — 동일 질문으로 새 응답을 생성한다."""
    conv = conversation_service.get_conversation(db, membership.workspace_id, current_user.id, conversation_id)
    old = db.scalar(select(AssistantMessage).where(
        AssistantMessage.id == message_id,
        AssistantMessage.conversation_id == conv.id,
        AssistantMessage.workspace_id == membership.workspace_id,
    ))
    if old is None:
        raise NotFoundError("메시지를 찾을 수 없습니다")
    if old.role != "assistant" or old.status not in ("failed", "interrupted"):
        raise ValidationAppError("실패 또는 중단된 응답만 재시도할 수 있습니다")
    user_msg = db.scalar(select(AssistantMessage).where(
        AssistantMessage.conversation_id == conv.id,
        AssistantMessage.role == "user",
        AssistantMessage.id < old.id,
    ).order_by(AssistantMessage.id.desc()))
    if user_msg is None:
        raise NotFoundError("원본 질문을 찾을 수 없습니다")
    assistant_msg = chat_service.submit_question(db, membership, current_user, conv, user_msg.content)
    return assistant_msg

# ── 5단계-4 업무 실행 제안·승인 API ──
# 실제 업무 실행은 5단계-5에서 구현 — 이 API는 제안 데이터와 승인 상태만 관리한다.

def _active_modules(db: Session, workspace_id: int) -> list[str]:
    """워크스페이스의 활성 모듈 코드 목록 — 승인 시점 재검증에 사용."""
    rows = db.scalars(select(ModuleSetting).where(ModuleSetting.workspace_id == workspace_id)).all()
    return [row.module_code for row in rows if row.enabled]


def _ws_type(db: Session, workspace_id: int) -> str:
    from app.db.models.core import Workspace
    ws = db.get(Workspace, workspace_id)
    return ws.type if ws else ""


@router.get("/write-tools", response_model=list[WriteToolSpecResponse])
def list_write_tools(membership: AssistantMembership, db: Session = Depends(get_db)):
    """현재 워크스페이스 유형에서 제안 가능한 업무 목록 — 조회 도구와 분리된 쓰기 허용 목록."""
    ws_type = _ws_type(db, membership.workspace_id)
    return [spec.public_dict() for spec in spec_for_ws(ws_type)]


@router.post("/proposals", response_model=ProposalResponse, status_code=201)
def create_proposal(
    req: ProposalCreateRequest,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """업무 실행 제안 생성 — 실제 업무 데이터는 변경하지 않는다."""
    if req.conversation_id or req.message_id:
        conversation_service.validate_conversation_reference(
            db, membership.workspace_id, current_user.id, req.conversation_id, req.message_id
        )
    action = proposal_service.create_proposal(
        db, membership.workspace_id, current_user.id, membership.role,
        _active_modules(db, membership.workspace_id),
        req.action_type, req.extracted, req.conversation_id, req.message_id, req.idempotency_key,
    )
    db.commit()
    return action


@router.get("/proposals", response_model=Page[ProposalResponse])
def list_proposals(
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
    page: int = Query(default=1, ge=1),
    size: int = Query(default=20, ge=1, le=100),
    status: str | None = Query(default=None),
):
    """현재 워크스페이스의 제안 목록 — 요청자 본인 또는 owner/admin."""
    stmt = select(proposal_service.AssistantPendingAction).where(
        proposal_service.AssistantPendingAction.workspace_id == membership.workspace_id
    )
    if membership.role not in (MemberRole.OWNER, MemberRole.ADMIN):
        stmt = stmt.where(proposal_service.AssistantPendingAction.requester_id == current_user.id)
    if status:
        stmt = stmt.where(proposal_service.AssistantPendingAction.status == status)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(proposal_service.AssistantPendingAction.id.desc())
                      .offset((page - 1) * size).limit(size)).all()
    return Page(items=list(rows), total=total, page=page, size=size)


@router.get("/proposals/{action_id}", response_model=ProposalResponse)
def get_proposal(
    action_id: int,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    action = proposal_service.get_proposal(db, membership.workspace_id, action_id)
    if action.requester_id != current_user.id and membership.role not in (MemberRole.OWNER, MemberRole.ADMIN):
        raise ValidationAppError("다른 사용자의 업무 제안입니다", code="PROPOSAL_FORBIDDEN")
    return action


@router.post("/proposals/{action_id}/edit", response_model=ProposalResponse)
def edit_proposal(
    action_id: int,
    req: ProposalEditRequest,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """사용자 수정 — 허용 필드만, 낙관적 잠금, 서버 재검증, 승인 무효화."""
    action = proposal_service.edit_proposal(
        db, membership.workspace_id, current_user.id, membership.role,
        _active_modules(db, membership.workspace_id),
        action_id, req.edits, req.expected_version, req.edit_reason,
    )
    db.commit()
    return action


@router.post("/proposals/{action_id}/revalidate", response_model=ProposalResponse)
def revalidate_proposal(
    action_id: int,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """최신 데이터 재검증 — 승인 전 확인."""
    action = proposal_service.revalidate_proposal(
        db, membership.workspace_id, current_user.id, membership.role,
        _active_modules(db, membership.workspace_id), action_id,
    )
    db.commit()
    return action


@router.post("/proposals/{action_id}/approve", response_model=ProposalResponse)
def approve_proposal(
    action_id: int,
    req: ProposalApproveRequest,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """명시적 승인 — 실제 업무는 실행하지 않는다. 채팅 자연어는 승인으로 인정하지 않는다."""
    action = proposal_service.approve_proposal(
        db, membership.workspace_id, current_user.id, membership.role,
        _active_modules(db, membership.workspace_id), action_id, req.expected_version,
    )
    db.commit()
    return action


@router.post("/proposals/{action_id}/reject", response_model=ProposalResponse)
def reject_proposal(
    action_id: int,
    req: ProposalRejectRequest,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    action = proposal_service.reject_proposal(
        db, membership.workspace_id, current_user.id, membership.role,
        _active_modules(db, membership.workspace_id), action_id, req.reason or "",
    )
    db.commit()
    return action


@router.post("/proposals/{action_id}/cancel", response_model=ProposalResponse)
def cancel_proposal(
    action_id: int,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    action = proposal_service.cancel_proposal(
        db, membership.workspace_id, current_user.id, membership.role,
        _active_modules(db, membership.workspace_id), action_id,
    )
    db.commit()
    return action


# ── 5단계-5 실제 업무 실행 API ──

@router.post("/proposals/{action_id}/execute", response_model=ExecutionResponse)
def execute_proposal(
    action_id: int,
    req: ProposalExecuteRequest,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
    idempotency_key: str | None = Header(default=None, alias="Idempotency-Key"),
):
    """승인된 업무를 실제 실행 — 요청 본문의 업무 데이터는 허용하지 않는다.

    서버에 저장된 승인 payload와 승인 해시만 사용하며, 승인과 별개의 명시적 호출이다.
    LLM 도구 호출 경로에서는 이 API를 호출하지 않는다.
    """
    return execution_service.execute_proposal(
        db, membership.workspace_id, current_user.id, membership.role,
        _active_modules(db, membership.workspace_id), action_id,
        req.expected_version, req.confirm, idempotency_key,
    )


@router.get("/proposals/{action_id}/execution", response_model=ExecutionResponse)
def get_execution(
    action_id: int,
    membership: AssistantMembership,
    current_user: CurrentUser,
    db: Session = Depends(get_db),
):
    """실행 상태·결과 조회 — 응답 유실 후 재시도 전 기존 결과 확인용."""
    action = proposal_service.get_proposal(db, membership.workspace_id, action_id)
    if action.requester_id != current_user.id and membership.role not in (MemberRole.OWNER, MemberRole.ADMIN):
        raise ValidationAppError("다른 사용자의 업무 실행 결과입니다", code="PROPOSAL_FORBIDDEN")
    return execution_service.get_execution_result(db, membership.workspace_id, action_id)

