"""assistant_messages meta_json — 의도/도구/답변 구조화 메타데이터.

5단계-3: 자연어 의도 분류 결과, 선택된 조회 도구, 도구 실행 ID, 서버 계산 근거 수치,
출처 링크, 추가 확인 질문, 답변 검증 결과를 원문 content와 분리해 구조화 저장한다.
content(4000자)에 JSON을 섞지 않아 사용자 응답 본문과 시스템 메타데이터를 분리한다.

Revision ID: c2d3e4f5a6b7
Revises: b1c2d3e4f5a6
"""
import sqlalchemy as sa
from alembic import op

revision = "c2d3e4f5a6b7"
down_revision = "b1c2d3e4f5a6"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("assistant_messages", sa.Column("meta_json", sa.JSON(), nullable=True))


def downgrade() -> None:
    op.drop_column("assistant_messages", "meta_json")
