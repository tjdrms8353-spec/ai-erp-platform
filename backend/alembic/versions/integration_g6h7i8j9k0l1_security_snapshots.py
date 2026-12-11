"""외부 ERP 연동 보안 및 영속 스냅샷 — 7단계.

Revision ID: g6h7i8j9k0l1
Revises: f5a6b7c8d9e0
"""
import sqlalchemy as sa
from alembic import op

revision = "g6h7i8j9k0l1"
down_revision = "f5a6b7c8d9e0"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "integration_clients",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("allowed_workspace_ids", sa.JSON(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rate_limit_per_minute", sa.Integer(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name", name="uq_integration_clients_name"),
        sa.UniqueConstraint("token_hash", name="uq_integration_clients_token_hash"),
    )
    op.create_index(op.f("ix_integration_clients_name"), "integration_clients", ["name"])
    op.create_index(op.f("ix_integration_clients_token_hash"), "integration_clients", ["token_hash"])
    op.create_table(
        "integration_snapshots",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("snapshot_id", sa.String(length=80), nullable=False),
        sa.Column("client_id", sa.Integer(), nullable=False),
        sa.Column("workspace_id", sa.Integer(), nullable=False),
        sa.Column("as_of_date", sa.String(length=10), nullable=False),
        sa.Column("rows_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["client_id"], ["integration_clients.id"]),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspaces.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("snapshot_id", name="uq_integration_snapshots_snapshot_id"),
    )
    op.create_index(op.f("ix_integration_snapshots_client_id"), "integration_snapshots", ["client_id"])
    op.create_index(op.f("ix_integration_snapshots_workspace_id"), "integration_snapshots", ["workspace_id"])
    op.create_index(op.f("ix_integration_snapshots_snapshot_id"), "integration_snapshots", ["snapshot_id"])
    op.create_index(op.f("ix_integration_snapshots_expires_at"), "integration_snapshots", ["expires_at"])


def downgrade() -> None:
    op.drop_index(op.f("ix_integration_snapshots_expires_at"), table_name="integration_snapshots")
    op.drop_index(op.f("ix_integration_snapshots_snapshot_id"), table_name="integration_snapshots")
    op.drop_index(op.f("ix_integration_snapshots_workspace_id"), table_name="integration_snapshots")
    op.drop_index(op.f("ix_integration_snapshots_client_id"), table_name="integration_snapshots")
    op.drop_table("integration_snapshots")
    op.drop_index(op.f("ix_integration_clients_token_hash"), table_name="integration_clients")
    op.drop_index(op.f("ix_integration_clients_name"), table_name="integration_clients")
    op.drop_table("integration_clients")
