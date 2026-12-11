"""AI 업무 비서 대화·메시지·도구 실행 이력 모델.

안전 원칙:
- 대화는 기본적으로 생성 사용자 소유이며 같은 워크스페이스라도 자동 공유하지 않는다.
- 메시지 role은 서버만 통제한다. 사용자 API는 user 메시지만 생성할 수 있다.
- 도구 실행은 read-only registry만 허용하고 업무 테이블 변경과 분리한다.
- pending action은 향후 승인 실행을 위한 설계 기반일 뿐, 5단계-1/2에서는 실행 API를 제공하지 않는다.
"""
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, JSON, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.models.core.mixins import TimestampMixin, _utcnow

CONVERSATION_STATUSES = ("active", "archived")
MESSAGE_ROLES = ("user", "assistant", "system", "tool")
# 5단계-3: querying(조회 중)/answering(답변 생성 중)/needs_clarification(추가 확인 필요)/interrupted(서버 중단) 추가
MESSAGE_STATUSES = (
    "pending", "processing", "querying", "answering", "completed",
    "needs_clarification", "failed", "cancelled", "interrupted",
)
TOOL_RUN_STATUSES = ("pending", "running", "completed", "failed", "timeout", "cancelled")
# 5단계-4: 정보 부족/검토 필요/검증 실패/승인 대기/승인 완료/반려/취소/만료
# 5단계-5: executing/executed/execution_failed는 승인 후 별도 명시적 실행에서만 전이
PENDING_ACTION_STATUSES = (
    "needs_info", "review_ready", "validation_failed", "pending_approval",
    "approved", "rejected", "cancelled", "expired",
    "execution_pending", "executing", "executed", "execution_failed",
    # 5단계-1 하위 호환(기존 pending/failed는 신규 생성하지 않음)
    "pending", "failed",
)


class AssistantConversation(Base, TimestampMixin):
    __tablename__ = "assistant_conversations"
    __table_args__ = (
        Index("ix_assistant_conv_ws_user", "workspace_id", "user_id", "last_message_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False, index=True)
    last_message_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 장기 대화 요약 정책용 — 5단계-3에서 서버가 생성. 원시 전체 이력 대체용이며 사용자 입력 직접 저장 아님.
    context_summary: Mapped[str | None] = mapped_column(String(2000), nullable=True)
    # 요약 버전 관리 — {version, covered_message_count, generated_at, is_real_llm}. 원본 메시지는 삭제하지 않음.
    context_summary_meta: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    messages = relationship("AssistantMessage", back_populates="conversation")


class AssistantMessage(Base, TimestampMixin):
    __tablename__ = "assistant_messages"
    __table_args__ = (
        Index("ix_assistant_msg_conv_created", "conversation_id", "created_at"),
        Index("ix_assistant_msg_ws_created", "workspace_id", "created_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[int] = mapped_column(ForeignKey("assistant_conversations.id"), nullable=False, index=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    role: Mapped[str] = mapped_column(String(20), nullable=False)
    content: Mapped[str] = mapped_column(String(4000), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="completed", nullable=False)
    provider: Mapped[str | None] = mapped_column(String(30), nullable=True)
    model: Mapped[str | None] = mapped_column(String(100), nullable=True)
    prompt_version: Mapped[str | None] = mapped_column(String(20), nullable=True)
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    processing_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # 5단계-3: 의도 분류 결과/선택 도구/도구 실행 ID/서버 근거 수치/출처 링크/검증 결과 구조화 메타데이터
    meta_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    conversation = relationship("AssistantConversation", back_populates="messages")


class AssistantToolRun(Base, TimestampMixin):
    __tablename__ = "assistant_tool_runs"
    __table_args__ = (
        Index("ix_assistant_tool_ws_time", "workspace_id", "executed_at"),
        Index("ix_assistant_tool_conv", "conversation_id", "executed_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("assistant_conversations.id"), nullable=True, index=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("assistant_messages.id"), nullable=True, index=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), nullable=False, index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    tool_code: Mapped[str] = mapped_column(String(80), nullable=False)
    input_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    result_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="completed", nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    executed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)


class AssistantPendingAction(Base, TimestampMixin):
    """향후 업무 실행 승인 기반 — 5단계-1/2에서는 생성·실행 API를 제공하지 않는다."""

    __tablename__ = "assistant_pending_actions"
    __table_args__ = (
        UniqueConstraint("workspace_id", "idempotency_key", name="uq_assistant_pending_ws_key"),
        Index("ix_assistant_pending_ws_status", "workspace_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), nullable=False, index=True)
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("assistant_conversations.id"), nullable=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("assistant_messages.id"), nullable=True)
    requester_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    approver_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    action_type: Mapped[str] = mapped_column(String(80), nullable=False)
    payload_json: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    result_record_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    result_record_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    # ── 5단계-4 확장: 검토·수정·승인 시스템 ──
    # payload_json은 정규화된 현재 업무 데이터(최신 검증 기준). 원본 추출값과 사용자 수정값은 별도 보존.
    ai_extracted_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # LLM 원본 추출(불변)
    user_edited_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)   # 사용자 수정 스냅샷
    validation_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)    # 최근 서버 검증 결과
    preview_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)       # 업무 영향 미리보기
    risk_level: Mapped[str | None] = mapped_column(String(20), nullable=True)
    version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)     # 낙관적 잠금
    approval_hash: Mapped[str | None] = mapped_column(String(64), nullable=True) # 승인 시점 데이터 해시
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    rejected_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    reject_reason: Mapped[str | None] = mapped_column(String(500), nullable=True)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    expires_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_editor_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    last_edit_reason: Mapped[str | None] = mapped_column(String(300), nullable=True)


class AssistantActionExecution(Base, TimestampMixin):
    """승인된 AI 업무 제안의 실제 실행 이력 — 문서 review_jobs와 분리된 출처.

    성공은 pending action 상태 전이와 같은 트랜잭션으로만 확정한다.
    실패는 원자적 실행 트랜잭션 롤백 후 별도 트랜잭션으로 기록한다.
    """

    __tablename__ = "assistant_action_executions"
    __table_args__ = (
        UniqueConstraint("pending_action_id", name="uq_assistant_execution_action"),
        UniqueConstraint("workspace_id", "idempotency_key", name="uq_assistant_execution_ws_key"),
        Index("ix_assistant_execution_ws_status", "workspace_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    pending_action_id: Mapped[int] = mapped_column(ForeignKey("assistant_pending_actions.id"), nullable=False, index=True)
    workspace_id: Mapped[int] = mapped_column(ForeignKey("workspaces.id"), nullable=False, index=True)
    conversation_id: Mapped[int | None] = mapped_column(ForeignKey("assistant_conversations.id"), nullable=True)
    message_id: Mapped[int | None] = mapped_column(ForeignKey("assistant_messages.id"), nullable=True)
    executor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    action_type: Mapped[str] = mapped_column(String(80), nullable=False)
    approved_version: Mapped[int] = mapped_column(Integer, nullable=False)
    approval_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="executing", nullable=False)
    idempotency_key: Mapped[str] = mapped_column(String(128), nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_utcnow, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    result_record_type: Mapped[str | None] = mapped_column(String(40), nullable=True)
    result_record_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    result_json: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    link_path: Mapped[str | None] = mapped_column(String(200), nullable=True)
    error_code: Mapped[str | None] = mapped_column(String(40), nullable=True)
    error_detail: Mapped[str | None] = mapped_column(String(500), nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
