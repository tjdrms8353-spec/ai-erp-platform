"""document_types + mapping_jobs — 4단계-4 문서 유형별 데이터 매핑

Revision ID: f7a4b5c6d8e9
Revises: e6f3a4b5c7d8
Create Date: 2026-12-07

- document_types: 문서 유형 마스터(시스템 기본 workspace_id NULL + 워크스페이스 커스텀)
- mapping_jobs: 매핑 작업(후보 데이터만 — 실제 업무 테이블에는 쓰지 않음)
"""
from alembic import op
import sqlalchemy as sa

revision = "f7a4b5c6d8e9"
down_revision = "e6f3a4b5c7d8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "document_types",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id"), nullable=True),
        sa.Column("code", sa.String(30), nullable=False),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("workspace_types", sa.JSON(), nullable=False),
        sa.Column("target_candidates", sa.JSON(), nullable=False),
        sa.Column("required_fields", sa.JSON(), nullable=False),
        sa.Column("optional_fields", sa.JSON(), nullable=False),
        sa.Column("field_mapping", sa.JSON(), nullable=False),
        sa.Column("validation_rules", sa.JSON(), nullable=False),
        sa.Column("is_system", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("1")),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
        sa.UniqueConstraint("workspace_id", "code", "version", name="uq_document_types_ws_code_ver"),
    )
    op.create_index("ix_document_types_ws", "document_types", ["workspace_id", "is_active"])

    op.create_table(
        "mapping_jobs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column("workspace_id", sa.Integer(), sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("uploaded_file_id", sa.Integer(), sa.ForeignKey("uploaded_files.id"), nullable=False),
        sa.Column("ai_analysis_id", sa.Integer(), sa.ForeignKey("ai_analyses.id"), nullable=False),
        sa.Column("requester_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="pending"),
        sa.Column("doc_type_code", sa.String(30), nullable=False),
        sa.Column("target_code", sa.String(40), nullable=True),
        sa.Column("direction", sa.String(10), nullable=True),
        sa.Column("doc_type_version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("mapped_data", sa.JSON(), nullable=False),
        sa.Column("candidates", sa.JSON(), nullable=False),
        sa.Column("validation", sa.JSON(), nullable=False),
        sa.Column("duplicates", sa.JSON(), nullable=False),
        sa.Column("warnings", sa.JSON(), nullable=False),
        sa.Column("errors", sa.JSON(), nullable=False),
        sa.Column("remap_of_id", sa.Integer(), sa.ForeignKey("mapping_jobs.id"), nullable=True),
        sa.Column("mapping_key", sa.String(200), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_mapping_jobs_ws", "mapping_jobs", ["workspace_id", "created_at"])
    op.create_index("ix_mapping_jobs_analysis", "mapping_jobs", ["ai_analysis_id"])
    op.create_index("ix_mapping_jobs_workspace_id", "mapping_jobs", ["workspace_id"])
    op.create_index("ix_mapping_jobs_status", "mapping_jobs", ["status"])


def downgrade() -> None:
    op.drop_table("mapping_jobs")
    op.drop_table("document_types")
