"""assistant_action_executions 실행 이력 테이블 — 5단계-5.

승인된 AI 업무 제안의 실제 실행 상태, 멱등키, 승인 스냅샷,
실제 업무 레코드 연결 및 실패 복구 정보를 저장한다.

Revision ID: f5a6b7c8d9e0
Revises: e4f5a6b7c8d9
"""
import sqlalchemy as sa
from alembic import op

revision = "f5a6b7c8d9e0"
down_revision = "e4f5a6b7c8d9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assistant_action_executions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("pending_action_id", sa.Integer(), nullable=False),
        sa.Column("workspace_id", sa.Integer(), nullable=False),
        sa.Column("conversation_id", sa.Integer(), nullable=True),
        sa.Column("message_id", sa.Integer(), nullable=True),
        sa.Column("executor_id", sa.Integer(), nullable=False),
        sa.Column("action_type", sa.String(length=80), nullable=False),
        sa.Column("approved_version", sa.Integer(), nullable=False),
        sa.Column("approval_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("idempotency_key", sa.String(length=128), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("result_record_type", sa.String(length=40), nullable=True),
        sa.Column("result_record_id", sa.Integer(), nullable=True),
        sa.Column("result_json", sa.JSON(), nullable=True),
        sa.Column("link_path", sa.String(length=200), nullable=True),
        sa.Column("error_code", sa.String(length=40), nullable=True),
        sa.Column("error_detail", sa.String(length=500), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deleted_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(["conversation_id"], ["assistant_conversations.id"]),
        sa.ForeignKeyConstraint(["executor_id"], ["users.id"]),
        sa.ForeignKeyConstraint(["message_id"], ["assistant_messages.id"]),
        sa.ForeignKeyConstraint(["pending_action_id"], ["assistant_pending_actions.id"]),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("pending_action_id", name="uq_assistant_execution_action"),
        sa.UniqueConstraint("workspace_id", "idempotency_key", name="uq_assistant_execution_ws_key"),
    )
    op.create_index("ix_assistant_execution_ws_status", "assistant_action_executions", ["workspace_id", "status"])
    op.create_index(op.f("ix_assistant_action_executions_pending_action_id"), "assistant_action_executions", ["pending_action_id"])
    op.create_index(op.f("ix_assistant_action_executions_workspace_id"), "assistant_action_executions", ["workspace_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_assistant_action_executions_workspace_id"), table_name="assistant_action_executions")
    op.drop_index(op.f("ix_assistant_action_executions_pending_action_id"), table_name="assistant_action_executions")
    op.drop_index("ix_assistant_execution_ws_status", table_name="assistant_action_executions")
    op.drop_table("assistant_action_executions")
