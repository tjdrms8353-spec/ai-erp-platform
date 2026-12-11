"""assistant foundation — 5단계-1 대화/도구 이력/pending action 설계 기반

Revision ID: b1c2d3e4f5a6
Revises: a8b5c6d7e9f0
Create Date: 2026-12-08
"""
from alembic import op
import sqlalchemy as sa

revision = "b1c2d3e4f5a6"
down_revision = "a8b5c6d7e9f0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assistant_conversations",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="active"),
        sa.Column("last_message_at", sa.DateTime(), nullable=True),
        sa.Column("context_summary", sa.String(2000), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_assistant_conv_ws_user", "assistant_conversations", ["workspace_id", "user_id", "last_message_at"])
    op.create_index("ix_assistant_conversations_workspace_id", "assistant_conversations", ["workspace_id"])
    op.create_index("ix_assistant_conversations_user_id", "assistant_conversations", ["user_id"])
    op.create_index("ix_assistant_conversations_status", "assistant_conversations", ["status"])

    op.create_table(
        "assistant_messages",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("assistant_conversations.id"), nullable=False),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("role", sa.String(20), nullable=False),
        sa.Column("content", sa.String(4000), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="completed"),
        sa.Column("provider", sa.String(30), nullable=True),
        sa.Column("model", sa.String(100), nullable=True),
        sa.Column("prompt_version", sa.String(20), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("processing_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(40), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_assistant_msg_conv_created", "assistant_messages", ["conversation_id", "created_at"])
    op.create_index("ix_assistant_msg_ws_created", "assistant_messages", ["workspace_id", "created_at"])
    op.create_index("ix_assistant_messages_workspace_id", "assistant_messages", ["workspace_id"])
    op.create_index("ix_assistant_messages_conversation_id", "assistant_messages", ["conversation_id"])

    op.create_table(
        "assistant_tool_runs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("assistant_conversations.id"), nullable=True),
        sa.Column("message_id", sa.Integer(), sa.ForeignKey("assistant_messages.id"), nullable=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("tool_code", sa.String(80), nullable=False),
        sa.Column("input_json", sa.JSON(), nullable=False),
        sa.Column("result_json", sa.JSON(), nullable=True),
        sa.Column("status", sa.String(20), nullable=False, server_default="completed"),
        sa.Column("duration_ms", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(40), nullable=True),
        sa.Column("executed_at", sa.DateTime(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_assistant_tool_ws_time", "assistant_tool_runs", ["workspace_id", "executed_at"])
    op.create_index("ix_assistant_tool_conv", "assistant_tool_runs", ["conversation_id", "executed_at"])
    op.create_index("ix_assistant_tool_runs_workspace_id", "assistant_tool_runs", ["workspace_id"])
    op.create_index("ix_assistant_tool_runs_user_id", "assistant_tool_runs", ["user_id"])

    op.create_table(
        "assistant_pending_actions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("conversation_id", sa.Integer(), sa.ForeignKey("assistant_conversations.id"), nullable=True),
        sa.Column("message_id", sa.Integer(), sa.ForeignKey("assistant_messages.id"), nullable=True),
        sa.Column("requester_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approver_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("action_type", sa.String(80), nullable=False),
        sa.Column("payload_json", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("idempotency_key", sa.String(128), nullable=False),
        sa.Column("result_record_type", sa.String(40), nullable=True),
        sa.Column("result_record_id", sa.Integer(), nullable=True),
        sa.Column("error_code", sa.String(40), nullable=True),
        sa.Column("error_detail", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("workspace_id", "idempotency_key", name="uq_assistant_pending_ws_key"),
    )
    op.create_index("ix_assistant_pending_ws_status", "assistant_pending_actions", ["workspace_id", "status"])
    op.create_index("ix_assistant_pending_actions_workspace_id", "assistant_pending_actions", ["workspace_id"])


def downgrade() -> None:
    op.drop_table("assistant_pending_actions")
    op.drop_table("assistant_tool_runs")
    op.drop_table("assistant_messages")
    op.drop_table("assistant_conversations")
