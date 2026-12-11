"""ai_analyses table — 4단계-3 AI 문서 분석

Revision ID: e6f3a4b5c7d8
Revises: d5e2b3c4a6f7
"""
from alembic import op
import sqlalchemy as sa

revision = "e6f3a4b5c7d8"
down_revision = "d5e2b3c4a6f7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ai_analyses",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("uploaded_file_id", sa.Integer(), sa.ForeignKey("uploaded_files.id"), nullable=False),
        sa.Column("ocr_job_id", sa.Integer(), sa.ForeignKey("ocr_jobs.id"), nullable=False),
        sa.Column("requester_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("provider", sa.String(30), nullable=False),
        sa.Column("model", sa.String(60), nullable=False, server_default=""),
        sa.Column("model_version", sa.String(40), nullable=False, server_default=""),
        sa.Column("prompt_version", sa.String(20), nullable=False, server_default=""),
        sa.Column("schema_version", sa.String(20), nullable=False, server_default=""),
        sa.Column("is_real_llm", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("analysis_key", sa.String(200), nullable=False),
        sa.Column("doc_type", sa.String(30), nullable=True),
        sa.Column("doc_type_candidates", sa.JSON(), nullable=False),
        sa.Column("extracted", sa.JSON(), nullable=False),
        sa.Column("evidence", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("needs_review", sa.Boolean(), nullable=False, server_default="1"),
        sa.Column("review_reason", sa.String(300), nullable=True),
        sa.Column("input_tokens", sa.Integer(), nullable=True),
        sa.Column("output_tokens", sa.Integer(), nullable=True),
        sa.Column("cost_krw", sa.Float(), nullable=True),
        sa.Column("cost_estimated", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("error_code", sa.String(40), nullable=True),
        sa.Column("error_detail", sa.String(500), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("elapsed_ms", sa.BigInteger(), nullable=True),
        sa.Column("finished_at", sa.String(40), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_ai_analyses_workspace_id", "ai_analyses", ["workspace_id"])
    op.create_index("ix_ai_analyses_status", "ai_analyses", ["status"])
    op.create_index("ix_ai_analyses_key", "ai_analyses", ["uploaded_file_id", "analysis_key"])
    op.create_index("ix_ai_analyses_ws", "ai_analyses", ["workspace_id", "created_at"])


def downgrade() -> None:
    op.drop_table("ai_analyses")
