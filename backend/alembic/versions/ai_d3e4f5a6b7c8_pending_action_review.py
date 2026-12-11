"""assistant_pending_actions 검토·승인 시스템 확장 — 5단계-4.

추가 컬럼:
- ai_extracted_json: LLM 원본 추출 데이터(불변 — 사용자 수정으로 덮어쓰지 않음)
- user_edited_json: 사용자 수정 스냅샷
- validation_json: 최근 서버 검증 결과(errors/confirmations/status)
- preview_json: 업무 영향 미리보기
- risk_level: 실행 위험 수준(low/medium)
- version: 낙관적 잠금 버전(수정·승인 시 증가)
- approval_hash: 승인 시점 데이터 해시 — 승인 이후 수정 감지·무효화용
- approved_at/rejected_at/reject_reason/cancelled_at/expires_at: 상태 전이 시각·사유
- last_editor_id/last_edit_reason: 수정 사용자·사유

Revision ID: d3e4f5a6b7c8
Revises: c2d3e4f5a6b7
"""
import sqlalchemy as sa
from alembic import op

revision = "d3e4f5a6b7c8"
down_revision = "c2d3e4f5a6b7"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("assistant_pending_actions", sa.Column("ai_extracted_json", sa.JSON(), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("user_edited_json", sa.JSON(), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("validation_json", sa.JSON(), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("preview_json", sa.JSON(), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("risk_level", sa.String(20), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("version", sa.Integer(), nullable=False, server_default="1"))
    op.add_column("assistant_pending_actions", sa.Column("approval_hash", sa.String(64), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("rejected_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("reject_reason", sa.String(500), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("last_editor_id", sa.Integer(), nullable=True))
    op.add_column("assistant_pending_actions", sa.Column("last_edit_reason", sa.String(300), nullable=True))


def downgrade() -> None:
    for col in ("ai_extracted_json", "user_edited_json", "validation_json", "preview_json", "risk_level",
                "version", "approval_hash", "approved_at", "rejected_at", "reject_reason",
                "cancelled_at", "expires_at", "last_editor_id", "last_edit_reason"):
        op.drop_column("assistant_pending_actions", col)
