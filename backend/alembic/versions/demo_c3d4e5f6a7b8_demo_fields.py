"""demo environment fields

Revision ID: demo_c3d4e5f6a7b8
Revises: storage_a1b2c3d4e5f6
Create Date: 2026-12-15

원클릭 데모 환경 식별·만료 필드 — 방문자별 격리 데모 계정/워크스페이스 구분용.
"""
from alembic import op
import sqlalchemy as sa

revision = "demo_c3d4e5f6a7b8"
down_revision = "storage_a1b2c3d4e5f6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("is_demo", sa.Boolean, nullable=False, server_default="0"))
    op.add_column("users", sa.Column("demo_expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("workspaces", sa.Column("is_demo", sa.Boolean, nullable=False, server_default="0"))
    op.create_index("ix_users_demo_expires", "users", ["demo_expires_at"])


def downgrade() -> None:
    op.drop_index("ix_users_demo_expires", table_name="users")
    op.drop_column("workspaces", "is_demo")
    op.drop_column("users", "demo_expires_at")
    op.drop_column("users", "is_demo")
