"""common uploaded_files table

Revision ID: c4f1a2b3d4e5
Revises: 5c01a8e2f3d4
Create Date: 2026-12-03 21:00:00.000000

4단계-1 공통 파일 관리 — B2B/B2C 공유 업로드 파일 메타데이터.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op


revision: str = 'c4f1a2b3d4e5'
down_revision: Union[str, None] = '5c01a8e2f3d4'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'uploaded_files',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('workspace_id', sa.Integer(), nullable=False),
        sa.Column('uploader_id', sa.Integer(), nullable=False),
        sa.Column('original_name', sa.String(length=255), nullable=False),
        sa.Column('storage_key', sa.String(length=64), nullable=False),
        sa.Column('storage_backend', sa.String(length=20), nullable=False),
        sa.Column('mime_type', sa.String(length=100), nullable=False),
        sa.Column('extension', sa.String(length=10), nullable=False),
        sa.Column('size', sa.BigInteger(), nullable=False),
        sa.Column('sha256', sa.String(length=64), nullable=False),
        sa.Column('status', sa.String(length=20), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(['workspace_id'], ['workspaces.id']),
        sa.ForeignKeyConstraint(['uploader_id'], ['users.id']),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('storage_key'),
    )
    op.create_index('ix_uploaded_files_workspace_id', 'uploaded_files', ['workspace_id'])
    op.create_index('ix_uploaded_files_sha256', 'uploaded_files', ['sha256'])
    op.create_index('ix_uploaded_files_ws_sha256', 'uploaded_files', ['workspace_id', 'sha256'])
    op.create_index('ix_uploaded_files_ws_created', 'uploaded_files', ['workspace_id', 'created_at'])

    # personal_documents.file_id → uploaded_files 참조 무결성 FK 추가
    # (기존 데이터 보존 — file_id는 현재 모두 NULL이므로 안전.
    #  SQLite는 ALTER ADD FK 미지원이므로 batch 모드로 테이블 재작성)
    with op.batch_alter_table('personal_documents') as batch_op:
        batch_op.create_foreign_key(
            'fk_personal_documents_file_id',
            'uploaded_files',
            ['file_id'], ['id'],
        )


def downgrade() -> None:
    with op.batch_alter_table('personal_documents') as batch_op:
        batch_op.drop_constraint('fk_personal_documents_file_id', type_='foreignkey')
    op.drop_index('ix_uploaded_files_ws_created', table_name='uploaded_files')
    op.drop_index('ix_uploaded_files_ws_sha256', table_name='uploaded_files')
    op.drop_index('ix_uploaded_files_sha256', table_name='uploaded_files')
    op.drop_index('ix_uploaded_files_workspace_id', table_name='uploaded_files')
    op.drop_table('uploaded_files')
