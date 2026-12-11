"""assistant_conversations 장기 요약 메타 컬럼 — 5단계-4.

context_summary_meta: 요약 버전 관리용 JSON
  {version, covered_message_count, generated_at, is_real_llm}
원본 메시지는 삭제하지 않고 보존한다 — 요약은 문맥 압축용일 뿐 대체가 아니다.

Revision ID: e4f5a6b7c8d9
Revises: d3e4f5a6b7c8
"""
import sqlalchemy as sa
from alembic import op

revision = "e4f5a6b7c8d9"
down_revision = "d3e4f5a6b7c8"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("assistant_conversations", sa.Column("context_summary_meta", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("assistant_conversations", "context_summary_meta")
