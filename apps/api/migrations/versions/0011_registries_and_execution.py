"""Add agent/tool registries and durable execution records."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0011_registries_execution"
down_revision = "0010_approvals"
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB


def _tenant_table(table: str, columns: list[sa.Column], indexes: list[str]) -> None:
    op.create_table(table, *columns)
    for column in indexes:
        op.create_index(f"ix_{table}_{column}", table, [column])
    op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {table}_organisation_policy ON {table} "
        "USING (organisation_id::text = current_setting('app.organisation_id', true)) "
        "WITH CHECK (organisation_id::text = current_setting('app.organisation_id', true))"
    )


def upgrade() -> None:
    op.create_table(
        "agents",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("key", sa.String(120), unique=True, nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text, server_default="", nullable=False),
        sa.Column("version", sa.Integer, server_default="1", nullable=False),
        sa.Column("is_active", sa.Boolean, server_default=sa.true(), nullable=False),
    )
    op.create_index("ix_agents_is_active", "agents", ["is_active"])
    op.create_table(
        "tools",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("key", sa.String(160), unique=True, nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("version", sa.Integer, server_default="1", nullable=False),
        sa.Column("input_schema", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("timeout_seconds", sa.Integer, server_default="60", nullable=False),
        sa.Column("requires_approval", sa.Boolean, server_default=sa.true(), nullable=False),
        sa.Column("is_active", sa.Boolean, server_default=sa.true(), nullable=False),
    )
    op.create_index("ix_tools_is_active", "tools", ["is_active"])
    _tenant_table(
        "tool_permissions",
        [
            sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id"), nullable=False),
            sa.Column("tool_id", UUID, sa.ForeignKey("tools.id", ondelete="CASCADE"), nullable=False),
            sa.Column("action_key", sa.String(160), nullable=False),
            sa.Column("allowed", sa.Boolean, server_default=sa.false(), nullable=False),
            sa.Column("scope", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
            sa.UniqueConstraint("organisation_id", "tool_id", "action_key"),
        ],
        ["organisation_id", "tool_id"],
    )
    _tenant_table(
        "execution_runs",
        [
            sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id"), nullable=False),
            sa.Column("task_id", UUID, sa.ForeignKey("tasks.id"), nullable=False),
            sa.Column("plan_id", UUID, sa.ForeignKey("plans.id"), nullable=False),
            sa.Column("status", sa.String(32), server_default="queued", nullable=False),
            sa.Column("attempt", sa.Integer, server_default="0", nullable=False),
            sa.Column("worker_id", sa.String(160), nullable=True),
            sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
            sa.Column("error_message", sa.Text, nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        ],
        ["organisation_id", "task_id", "plan_id", "status"],
    )
    _tenant_table(
        "execution_events",
        [
            sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id"), nullable=False),
            sa.Column("run_id", UUID, sa.ForeignKey("execution_runs.id", ondelete="CASCADE"), nullable=False),
            sa.Column("event_type", sa.String(100), nullable=False),
            sa.Column("payload", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        ],
        ["organisation_id", "run_id", "event_type"],
    )


def downgrade() -> None:
    for table, indexes in {
        "execution_events": ["organisation_id", "run_id", "event_type"],
        "execution_runs": ["organisation_id", "task_id", "plan_id", "status"],
        "tool_permissions": ["organisation_id", "tool_id"],
    }.items():
        op.execute(f"DROP POLICY IF EXISTS {table}_organisation_policy ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
        for column in indexes:
            op.drop_index(f"ix_{table}_{column}", table_name=table)
        op.drop_table(table)
    op.drop_index("ix_tools_is_active", table_name="tools")
    op.drop_table("tools")
    op.drop_index("ix_agents_is_active", table_name="agents")
    op.drop_table("agents")
