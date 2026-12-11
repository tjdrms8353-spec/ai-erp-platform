"""schema extension for 3단계-5C (customer relation / product flags / expense-customer link)

Revision ID: 5c01a8e2f3d4
Revises: f4a91b2c8e30
Create Date: 2026-12-02 18:00:00.000000

- customers.relation: 거래 관계 역할(customer/supplier/both). NULL=레거시(이력 불명확, 양쪽 허용)
  기존 거래처는 매출·매입 이력으로 확인 가능한 역할만 반영하고 불명확하면 NULL 유지(단정하지 않음)
- products.is_active/description/track_inventory: 기존 상품은 활성+재고관리 대상으로 기본값 유지
- expenses.customer_id: 선택적 거래처 참조(기존 경비는 NULL 유지)
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = '5c01a8e2f3d4'
down_revision: Union[str, None] = 'f4a91b2c8e30'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('customers', sa.Column('relation', sa.String(20), nullable=True))
    op.add_column('products', sa.Column(
        'is_active', sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column('products', sa.Column('description', sa.String(2000), nullable=True))
    op.add_column('products', sa.Column(
        'track_inventory', sa.Boolean(), nullable=False, server_default=sa.true()))
    # SQLite는 기존 테이블에 FK를 추가할 수 없어 batch 모드 사용 (MySQL/TiDB에서는 일반 ALTER로 처리됨)
    with op.batch_alter_table('expenses') as batch_op:
        batch_op.add_column(sa.Column('customer_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key(
            'fk_expenses_customer_id', 'customers', ['customer_id'], ['id'])
    op.create_index('ix_expenses_customer_id', 'expenses', ['customer_id'])

    # 기존 거래처 역할 백필 — 이력으로 확인 가능한 경우만 반영, 불명확하면 NULL 유지
    conn = op.get_bind()
    conn.execute(sa.text("""
        UPDATE customers SET relation = 'customer'
        WHERE id IN (SELECT DISTINCT customer_id FROM sales)
          AND id NOT IN (SELECT DISTINCT customer_id FROM purchases)
    """))
    conn.execute(sa.text("""
        UPDATE customers SET relation = 'supplier'
        WHERE id IN (SELECT DISTINCT customer_id FROM purchases)
          AND id NOT IN (SELECT DISTINCT customer_id FROM sales)
    """))
    conn.execute(sa.text("""
        UPDATE customers SET relation = 'both'
        WHERE id IN (SELECT DISTINCT customer_id FROM sales)
          AND id IN (SELECT DISTINCT customer_id FROM purchases)
    """))


def downgrade() -> None:
    op.drop_index('ix_expenses_customer_id', table_name='expenses')
    with op.batch_alter_table('expenses') as batch_op:
        batch_op.drop_constraint('fk_expenses_customer_id', type_='foreignkey')
        batch_op.drop_column('customer_id')
    op.drop_column('products', 'track_inventory')
    op.drop_column('products', 'description')
    op.drop_column('products', 'is_active')
    op.drop_column('customers', 'relation')
