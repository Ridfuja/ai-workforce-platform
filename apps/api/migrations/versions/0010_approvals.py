"""Add approval requests and append-only approval events."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0010_approvals"
down_revision = "0009_plans"
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB


def upgrade() -> None:
    op.create_table(
        "approvals",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("task_id", UUID, sa.ForeignKey("tasks.id"), nullable=False),
        sa.Column("plan_step_id", UUID, sa.ForeignKey("plan_steps.id"), nullable=False),
        sa.Column("requested_by_user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("required_role_key", sa.String(80), nullable=False),
        sa.Column("action_key", sa.String(160), nullable=False),
        sa.Column("payload_digest", sa.String(128), nullable=False),
        sa.Column("reason", sa.Text, server_default="", nullable=False),
        sa.Column("affected_resources", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("status", sa.String(32), server_default="requested", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("decided_by_user_id", UUID, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rejection_reason", sa.Text, nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint("status IN ('requested', 'approved', 'rejected', 'expired', 'cancelled')", name="ck_approvals_status"),
    )
    op.create_table(
        "approval_events",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("approval_id", UUID, sa.ForeignKey("approvals.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_user_id", UUID, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("event_type", sa.String(80), nullable=False),
        sa.Column("from_status", sa.String(32), nullable=True),
        sa.Column("to_status", sa.String(32), nullable=False),
        sa.Column("reason", sa.Text, server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    for table, columns in {
        "approvals": ["organisation_id", "task_id", "plan_step_id", "status"],
        "approval_events": ["organisation_id", "approval_id"],
    }.items():
        for column in columns:
            op.create_index(f"ix_{table}_{column}", table, [column])
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_organisation_policy ON {table} "
            "USING (organisation_id::text = current_setting('app.organisation_id', true)) "
            "WITH CHECK (organisation_id::text = current_setting('app.organisation_id', true))"
        )


def downgrade() -> None:
    for table, columns in {
        "approval_events": ["organisation_id", "approval_id"],
        "approvals": ["organisation_id", "task_id", "plan_step_id", "status"],
    }.items():
        op.execute(f"DROP POLICY IF EXISTS {table}_organisation_policy ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
        for column in columns:
            op.drop_index(f"ix_{table}_{column}", table_name=table)
        op.drop_table(table)
