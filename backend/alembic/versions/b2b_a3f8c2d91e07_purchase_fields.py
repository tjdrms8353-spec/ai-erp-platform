"""purchase fields (supply/tax/expected_date)

Revision ID: a3f8c2d91e07
Revises: 7793985a14e3
Create Date: 2026-11-30 18:00:00.000000

매입 공급가/부가세 분리 저장(매출과 동일 정책) + 입고 예정일.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'a3f8c2d91e07'
down_revision: Union[str, None] = '7793985a14e3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('purchases', sa.Column('expected_date', sa.Date(), nullable=True))
    op.add_column('purchases', sa.Column(
        'supply_amount', sa.Numeric(15, 2), nullable=False, server_default='0'))
    op.add_column('purchases', sa.Column(
        'tax_amount', sa.Numeric(15, 2), nullable=False, server_default='0'))


def downgrade() -> None:
    op.drop_column('purchases', 'tax_amount')
    op.drop_column('purchases', 'supply_amount')
    op.drop_column('purchases', 'expected_date')
