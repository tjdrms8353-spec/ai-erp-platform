"""storage usage counters

Revision ID: storage_a1b2c3d4e5f6
Revises: j9k0l1m2n3o4
Create Date: 2026-12-15

월간 저장소 요청 카운터 — 프로세스 재시작과 무관하게 유지되는 영속적 근사치.
애플리케이션 자체 제한용(Cloudflare 실제 청구량과는 별개).
"""
from alembic import op
import sqlalchemy as sa

revision = "storage_a1b2c3d4e5f6"
down_revision = "j9k0l1m2n3o4"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "storage_usage_counters",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("month", sa.String(7), nullable=False),
        sa.Column("count", sa.BigInteger, nullable=False, server_default="0"),
        sa.UniqueConstraint("kind", "month", name="uq_storage_usage_kind_month"),
    )


def downgrade() -> None:
    op.drop_table("storage_usage_counters")
