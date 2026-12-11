"""ocr_jobs table — 4단계-2 OCR 작업 및 결과

Revision ID: d5e2b3c4a6f7
Revises: c4f1a2b3d4e5
"""
from alembic import op
import sqlalchemy as sa

revision = "d5e2b3c4a6f7"
down_revision = "c4f1a2b3d4e5"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "ocr_jobs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("uploaded_file_id", sa.Integer(), sa.ForeignKey("uploaded_files.id"), nullable=False),
        sa.Column("requester_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("engine", sa.String(30), nullable=True),
        sa.Column("engine_version", sa.String(40), nullable=True),
        sa.Column("languages", sa.String(40), nullable=False, server_default="kor+eng"),
        sa.Column("settings_key", sa.String(120), nullable=False),
        sa.Column("total_pages", sa.Integer(), nullable=True),
        sa.Column("processed_pages", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("full_text", sa.Text(), nullable=True),
        sa.Column("pages", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=True),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("error_code", sa.String(40), nullable=True),
        sa.Column("error_detail", sa.String(500), nullable=True),
        sa.Column("retry_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("started_at", sa.String(40), nullable=True),
        sa.Column("finished_at", sa.String(40), nullable=True),
        sa.Column("elapsed_ms", sa.BigInteger(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_ocr_jobs_workspace_id", "ocr_jobs", ["workspace_id"])
    op.create_index("ix_ocr_jobs_uploaded_file_id", "ocr_jobs", ["uploaded_file_id"])
    op.create_index("ix_ocr_jobs_status", "ocr_jobs", ["status"])
    op.create_index("ix_ocr_jobs_file_settings", "ocr_jobs", ["uploaded_file_id", "settings_key"])
    op.create_index("ix_ocr_jobs_ws_created", "ocr_jobs", ["workspace_id", "created_at"])


def downgrade() -> None:
    op.drop_table("ocr_jobs")
