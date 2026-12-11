"""스키마 드리프트 정합 — 모델 선언과 실제 스키마 일치.

TiDB 실접속 검증(2026-12-11)에서 alembic check로 확인된 실항목 정리:
- assistant_pending_actions.last_editor_id: 모델은 users.id FK 선언, 마이그레이션 누락
- assistant_tool_runs.conversation_id/message_id: 모델 index=True, 단일 인덱스 누락
  (conversation_id는 복합 ix_assistant_tool_conv의 선행 컬럼으로 부분 커버되나 모델과 일치시킴)
- document_types.workspace_id: 모델 index=True, 단일 인덱스 누락
- ai_analyses.cost_krw: FLOAT → DOUBLE (모델 기본 추론 타입 일치)

Revision ID: j9k0l1m2n3o4
Revises: i8j9k0l1m2n3
"""
from alembic import op
import sqlalchemy as sa

revision = "j9k0l1m2n3o4"
down_revision = "i8j9k0l1m2n3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("assistant_pending_actions") as batch:
        batch.create_foreign_key(
            "fk_pending_actions_last_editor", "users", ["last_editor_id"], ["id"]
        )
    op.create_index(
        "ix_assistant_tool_runs_conversation_id", "assistant_tool_runs", ["conversation_id"]
    )
    op.create_index(
        "ix_assistant_tool_runs_message_id", "assistant_tool_runs", ["message_id"]
    )
    op.create_index("ix_document_types_workspace_id", "document_types", ["workspace_id"])
    with op.batch_alter_table("ai_analyses") as batch:
        batch.alter_column(
            "cost_krw",
            existing_type=sa.Float(),
            type_=sa.Double(),
            existing_nullable=True,
        )
    with op.batch_alter_table("ocr_jobs") as batch:
        batch.alter_column(
            "confidence",
            existing_type=sa.Float(),
            type_=sa.Double(),
            existing_nullable=True,
        )


def downgrade() -> None:
    with op.batch_alter_table("ocr_jobs") as batch:
        batch.alter_column(
            "confidence",
            existing_type=sa.Double(),
            type_=sa.Float(),
            existing_nullable=True,
        )
    with op.batch_alter_table("ai_analyses") as batch:
        batch.alter_column(
            "cost_krw",
            existing_type=sa.Double(),
            type_=sa.Float(),
            existing_nullable=True,
        )
    op.drop_index("ix_document_types_workspace_id", table_name="document_types")
    op.drop_index("ix_assistant_tool_runs_message_id", table_name="assistant_tool_runs")
    op.drop_index("ix_assistant_tool_runs_conversation_id", table_name="assistant_tool_runs")
    with op.batch_alter_table("assistant_pending_actions") as batch:
        batch.drop_constraint("fk_pending_actions_last_editor", type_="foreignkey")
