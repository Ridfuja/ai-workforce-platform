"""Add immutable plan revisions and ordered plan steps."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0009_plans"
down_revision = "0008_auth_session_security"
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB


def upgrade() -> None:
    op.create_table(
        "plans",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("task_id", UUID, sa.ForeignKey("tasks.id"), nullable=False),
        sa.Column("created_by_user_id", UUID, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("revision", sa.Integer, server_default="1", nullable=False),
        sa.Column("status", sa.String(32), server_default="proposed", nullable=False),
        sa.Column("explanation", sa.Text, server_default="", nullable=False),
        sa.Column("request_snapshot", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("task_id", "revision", name="uq_plans_task_revision"),
        sa.CheckConstraint("revision > 0", name="ck_plans_revision_positive"),
    )
    op.create_index("ix_plans_organisation_id", "plans", ["organisation_id"])
    op.create_index("ix_plans_task_id", "plans", ["task_id"])
    op.create_index("ix_plans_status", "plans", ["status"])

    op.create_table(
        "plan_steps",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id"), nullable=False),
        sa.Column("plan_id", UUID, sa.ForeignKey("plans.id", ondelete="CASCADE"), nullable=False),
        sa.Column("sequence", sa.Integer, nullable=False),
        sa.Column("step_key", sa.String(120), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("description", sa.Text, server_default="", nullable=False),
        sa.Column("agent_key", sa.String(120), nullable=False),
        sa.Column("tool_key", sa.String(120), nullable=True),
        sa.Column("input_payload", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("output_schema", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("requires_approval", sa.Boolean, server_default=sa.false(), nullable=False),
        sa.Column("status", sa.String(32), server_default="proposed", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("plan_id", "sequence", name="uq_plan_steps_plan_sequence"),
        sa.UniqueConstraint("plan_id", "step_key", name="uq_plan_steps_plan_key"),
        sa.CheckConstraint("sequence >= 0", name="ck_plan_steps_sequence_nonnegative"),
    )
    op.create_index("ix_plan_steps_organisation_id", "plan_steps", ["organisation_id"])
    op.create_index("ix_plan_steps_plan_id", "plan_steps", ["plan_id"])
    op.create_index("ix_plan_steps_status", "plan_steps", ["status"])

    for table in ("plans", "plan_steps"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_organisation_policy ON {table} "
            "USING (organisation_id::text = current_setting('app.organisation_id', true)) "
            "WITH CHECK (organisation_id::text = current_setting('app.organisation_id', true))"
        )


def downgrade() -> None:
    for table in ("plan_steps", "plans"):
        op.execute(f"DROP POLICY IF EXISTS {table}_organisation_policy ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_plan_steps_status", table_name="plan_steps")
    op.drop_index("ix_plan_steps_plan_id", table_name="plan_steps")
    op.drop_index("ix_plan_steps_organisation_id", table_name="plan_steps")
    op.drop_table("plan_steps")
    op.drop_index("ix_plans_status", table_name="plans")
    op.drop_index("ix_plans_task_id", table_name="plans")
    op.drop_index("ix_plans_organisation_id", table_name="plans")
    op.drop_table("plans")
