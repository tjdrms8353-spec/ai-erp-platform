"""연동 API 요청 제한 공유 카운터 테이블 추가 — 7단계.

Revision ID: i8j9k0l1m2n3
Revises: h7i8j9k0l1m2
"""
from alembic import op
import sqlalchemy as sa

revision = "i8j9k0l1m2n3"
down_revision = "h7i8j9k0l1m2"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_rate_windows",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("window_minute", sa.Integer(), nullable=False),
        sa.Column("count", sa.Integer(), nullable=False, server_default="0"),
        sa.ForeignKeyConstraint(["client_id"], ["integration_clients.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("client_id", "window_minute", name="uq_integration_rate_window"),
    )
    op.create_index("ix_integration_rate_windows_client_id", "integration_rate_windows", ["client_id"])


def downgrade() -> None:
    op.drop_index("ix_integration_rate_windows_client_id", table_name="integration_rate_windows")
    op.drop_table("integration_rate_windows")
