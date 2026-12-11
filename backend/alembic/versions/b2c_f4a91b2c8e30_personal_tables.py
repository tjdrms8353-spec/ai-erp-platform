"""b2c personal tables

Revision ID: f4a91b2c8e30
Revises: a3f8c2d91e07
Create Date: 2026-11-30 20:00:00.000000

B2C 개인 관리 6개 테이블 — PERSONAL 워크스페이스 전용.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'f4a91b2c8e30'
down_revision: Union[str, None] = 'a3f8c2d91e07'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'personal_accounts',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('type', sa.String(length=20), nullable=False),
        sa.Column('initial_balance', sa.Numeric(15, 2), nullable=False),
        sa.Column('balance', sa.Numeric(15, 2), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_personal_accounts_workspace_id', 'personal_accounts', ['workspace_id'])

    op.create_table(
        'personal_categories',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=True),
        sa.Column('name', sa.String(length=100), nullable=False),
        sa.Column('type', sa.String(length=10), nullable=False),
        sa.Column('is_system', sa.Boolean(), nullable=False),
        sa.Column('is_active', sa.Boolean(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_personal_categories_workspace_id', 'personal_categories', ['workspace_id'])

    op.create_table(
        'personal_transactions',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('account_id', sa.Integer(), nullable=False),
        sa.Column('category_id', sa.Integer(), nullable=True),
        sa.Column('txn_date', sa.Date(), nullable=False),
        sa.Column('type', sa.String(length=10), nullable=False),
        sa.Column('amount', sa.Numeric(15, 2), nullable=False),
        sa.Column('payment_method', sa.String(length=30), nullable=True),
        sa.Column('memo', sa.String(length=2000), nullable=True),
        sa.Column('document_id', sa.Integer(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['account_id'], ['personal_accounts.id']),
        sa.ForeignKeyConstraint(['category_id'], ['personal_categories.id']),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_personal_transactions_workspace_id', 'personal_transactions', ['workspace_id'])
    op.create_index('ix_personal_transactions_account_id', 'personal_transactions', ['account_id'])
    op.create_index('ix_personal_transactions_txn_date', 'personal_transactions', ['txn_date'])

    op.create_table(
        'personal_schedules',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.String(length=2000), nullable=True),
        sa.Column('start_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('end_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('all_day', sa.Boolean(), nullable=False),
        sa.Column('memo', sa.String(length=1000), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_personal_schedules_workspace_id', 'personal_schedules', ['workspace_id'])

    op.create_table(
        'personal_todos',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('description', sa.String(length=2000), nullable=True),
        sa.Column('due_date', sa.Date(), nullable=True),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('priority', sa.String(length=10), nullable=False),
        sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_personal_todos_workspace_id', 'personal_todos', ['workspace_id'])
    op.create_index('ix_personal_todos_status', 'personal_todos', ['status'])

    op.create_table(
        'personal_documents',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('file_id', sa.Integer(), nullable=True),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('doc_category', sa.String(length=50), nullable=True),
        sa.Column('doc_date', sa.Date(), nullable=True),
        sa.Column('description', sa.String(length=2000), nullable=True),
        sa.Column('tags', sa.JSON(), nullable=False),
        sa.Column('expires_at', sa.Date(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_personal_documents_workspace_id', 'personal_documents', ['workspace_id'])
    op.create_index('ix_personal_documents_doc_category', 'personal_documents', ['doc_category'])


def downgrade() -> None:
    op.drop_index('ix_personal_documents_doc_category', 'personal_documents')
    op.drop_index('ix_personal_documents_workspace_id', 'personal_documents')
    op.drop_table('personal_documents')
    op.drop_index('ix_personal_todos_status', 'personal_todos')
    op.drop_index('ix_personal_todos_workspace_id', 'personal_todos')
    op.drop_table('personal_todos')
    op.drop_index('ix_personal_schedules_workspace_id', 'personal_schedules')
    op.drop_table('personal_schedules')
    op.drop_index('ix_personal_transactions_txn_date', 'personal_transactions')
    op.drop_index('ix_personal_transactions_account_id', 'personal_transactions')
    op.drop_index('ix_personal_transactions_workspace_id', 'personal_transactions')
    op.drop_table('personal_transactions')
    op.drop_index('ix_personal_categories_workspace_id', 'personal_categories')
    op.drop_table('personal_categories')
    op.drop_index('ix_personal_accounts_workspace_id', 'personal_accounts')
    op.drop_table('personal_accounts')
