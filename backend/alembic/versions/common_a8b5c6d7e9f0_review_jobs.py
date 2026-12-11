"""review_jobs — 4단계-5 검토·승인·등록

Revision ID: a8b5c6d7e9f0
Revises: f7a4b5c6d8e9
Create Date: 2026-12-07
"""
from alembic import op
import sqlalchemy as sa

revision = "a8b5c6d7e9f0"
down_revision = "f7a4b5c6d8e9"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "review_jobs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("uploaded_file_id", sa.Integer(), sa.ForeignKey("uploaded_files.id"), nullable=False),
        sa.Column("ai_analysis_id", sa.Integer(), sa.ForeignKey("ai_analyses.id"), nullable=False),
        sa.Column("mapping_job_id", sa.Integer(), sa.ForeignKey("mapping_jobs.id"), nullable=False),
        sa.Column("requester_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("doc_type_code", sa.String(30), nullable=False),
        sa.Column("target_code", sa.String(40), nullable=True),
        sa.Column("direction", sa.String(10), nullable=True),
        sa.Column("edited_data", sa.JSON(), nullable=False),
        sa.Column("edit_history", sa.JSON(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("validation", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("reviewer_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approver_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=True),
        sa.Column("approved_at", sa.String(40), nullable=True),
        sa.Column("approved_version", sa.Integer(), nullable=True),
        sa.Column("approved_hash", sa.String(64), nullable=True),
        sa.Column("reject_reason", sa.String(500), nullable=True),
        sa.Column("registered_record_type", sa.String(40), nullable=True),
        sa.Column("registered_record_id", sa.Integer(), nullable=True),
        sa.Column("registered_at", sa.String(40), nullable=True),
        sa.Column("registered_payload", sa.JSON(), nullable=True),
        sa.Column("idempotency_key", sa.String(80), nullable=True),
        sa.Column("register_error_code", sa.String(40), nullable=True),
        sa.Column("register_error_detail", sa.String(500), nullable=True),
        sa.Column("register_attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("mapping_job_id", name="uq_review_jobs_mapping"),
    )
    op.create_index("ix_review_jobs_ws", "review_jobs", ["workspace_id", "created_at"])
    op.create_index("ix_review_jobs_status", "review_jobs", ["workspace_id", "status"])
    op.create_index("ix_review_jobs_workspace_id", "review_jobs", ["workspace_id"])
    op.create_index("ix_review_jobs_idempotency_key", "review_jobs", ["idempotency_key"])


def downgrade() -> None:
    op.drop_table("review_jobs")
