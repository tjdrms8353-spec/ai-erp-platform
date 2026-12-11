"""users token_version

Revision ID: 5ad1f5c69d5c
Revises: 402a8115d906
Create Date: 2026-11-26 23:03:03.397985

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '5ad1f5c69d5c'
down_revision: Union[str, None] = '402a8115d906'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "users",
        sa.Column("token_version", sa.Integer(), server_default="0", nullable=False),
    )


def downgrade() -> None:
    op.drop_column("users", "token_version")
