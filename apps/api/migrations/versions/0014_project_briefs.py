"""Add tenant-scoped Website/App Creation project briefs."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0014_project_briefs"
down_revision = "0013_skill_assignments_tests"
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB


def upgrade() -> None:
    op.create_table(
        "project_briefs",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", UUID, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("workspace_id", UUID, sa.ForeignKey("workspaces.id"), nullable=False),
        sa.Column("created_by_user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("revision", sa.Integer, server_default="1", nullable=False),
        sa.Column("status", sa.String(32), server_default="draft", nullable=False),
        sa.Column("goal", sa.Text, nullable=False),
        sa.Column("app_type", sa.String(80), nullable=False),
        sa.Column("target_users", sa.Text, server_default="", nullable=False),
        sa.Column("requested_features", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("design_preferences", sa.Text, server_default="", nullable=False),
        sa.Column("constraints", sa.Text, server_default="", nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("project_id", "revision", name="uq_project_briefs_project_revision"),
        sa.CheckConstraint("revision > 0", name="ck_project_briefs_revision_positive"),
        sa.CheckConstraint("status IN ('draft', 'submitted', 'planning', 'completed')", name="ck_project_briefs_status"),
    )
    for column in ("organisation_id", "project_id", "workspace_id", "status"):
        op.create_index(f"ix_project_briefs_{column}", "project_briefs", [column])
    op.execute("ALTER TABLE project_briefs ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE project_briefs FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY project_briefs_organisation_policy ON project_briefs "
        "USING (organisation_id::text = current_setting('app.organisation_id', true)) "
        "WITH CHECK (organisation_id::text = current_setting('app.organisation_id', true))"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS project_briefs_organisation_policy ON project_briefs")
    op.execute("ALTER TABLE project_briefs NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE project_briefs DISABLE ROW LEVEL SECURITY")
    for column in ("organisation_id", "project_id", "workspace_id", "status"):
        op.drop_index(f"ix_project_briefs_{column}", table_name="project_briefs")
    op.drop_table("project_briefs")
