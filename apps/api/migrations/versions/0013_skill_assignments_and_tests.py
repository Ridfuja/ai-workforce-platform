"""Add scoped skill assignments and validation test records."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0013_skill_assignments_tests"
down_revision = "0012_skills"
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB


def _tenant_table(name: str, columns: list[sa.Column], indexes: list[str]) -> None:
    op.create_table(name, *columns)
    for column in indexes:
        op.create_index(f"ix_{name}_{column}", name, [column])
    op.execute(f"ALTER TABLE {name} ENABLE ROW LEVEL SECURITY")
    op.execute(f"ALTER TABLE {name} FORCE ROW LEVEL SECURITY")
    op.execute(
        f"CREATE POLICY {name}_organisation_policy ON {name} "
        "USING (organisation_id::text = current_setting('app.organisation_id', true)) "
        "WITH CHECK (organisation_id::text = current_setting('app.organisation_id', true))"
    )


def upgrade() -> None:
    _tenant_table(
        "skill_assignments",
        [
            sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("skill_id", UUID, sa.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False),
            sa.Column("agent_key", sa.String(120), nullable=False),
            sa.Column("agent_version", sa.Integer, server_default="1", nullable=False),
            sa.Column("workspace_id", UUID, sa.ForeignKey("workspaces.id"), nullable=True),
            sa.Column("status", sa.String(32), server_default="active", nullable=False),
            sa.Column("assigned_by_user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
            sa.UniqueConstraint("organisation_id", "skill_id", "agent_key", "workspace_id", name="uq_skill_assignments_scope"),
        ],
        ["organisation_id", "skill_id", "workspace_id", "status"],
    )
    _tenant_table(
        "skill_test_runs",
        [
            sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("skill_id", UUID, sa.ForeignKey("skills.id", ondelete="CASCADE"), nullable=False),
            sa.Column("executed_by_user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("status", sa.String(32), server_default="passed", nullable=False),
            sa.Column("test_count", sa.Integer, server_default="1", nullable=False),
            sa.Column("passed_count", sa.Integer, server_default="1", nullable=False),
            sa.Column("failed_count", sa.Integer, server_default="0", nullable=False),
            sa.Column("results", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        ],
        ["organisation_id", "skill_id", "status"],
    )


def downgrade() -> None:
    for name, indexes in {
        "skill_test_runs": ["organisation_id", "skill_id", "status"],
        "skill_assignments": ["organisation_id", "skill_id", "workspace_id", "status"],
    }.items():
        op.execute(f"DROP POLICY IF EXISTS {name}_organisation_policy ON {name}")
        op.execute(f"ALTER TABLE {name} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {name} DISABLE ROW LEVEL SECURITY")
        for column in indexes:
            op.drop_index(f"ix_{name}_{column}", table_name=name)
        op.drop_table(name)
