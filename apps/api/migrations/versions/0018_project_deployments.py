"""Add tenant-scoped project deployment lifecycle records."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0018_project_deployments"
down_revision = "0017_build_verifications"
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "project_deployments",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("project_id", UUID, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("build_id", UUID, sa.ForeignKey("project_builds.id", ondelete="CASCADE"), nullable=False),
        sa.Column("environment", sa.String(32), nullable=False),
        sa.Column("status", sa.String(32), server_default="queued", nullable=False),
        sa.Column("provider_key", sa.String(80), nullable=True),
        sa.Column("url", sa.String(512), nullable=True),
        sa.Column("error_category", sa.String(80), nullable=True),
        sa.Column("requested_by_user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("approved_by_user_id", UUID, sa.ForeignKey("users.id"), nullable=True),
        sa.Column("deployed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("rolled_back_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "environment IN ('preview', 'staging', 'production')",
            name="ck_project_deployments_environment",
        ),
        sa.CheckConstraint(
            "status IN ('queued', 'deploying', 'active', 'failed', 'rolled_back', 'cancelled')",
            name="ck_project_deployments_status",
        ),
    )
    for column in ("organisation_id", "project_id", "build_id", "environment", "status"):
        op.create_index(f"ix_project_deployments_{column}", "project_deployments", [column])
    op.execute("ALTER TABLE project_deployments ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE project_deployments FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY project_deployments_organisation_policy ON project_deployments "
        "USING (organisation_id::text = current_setting('app.organisation_id', true)) "
        "WITH CHECK (organisation_id::text = current_setting('app.organisation_id', true))"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS project_deployments_organisation_policy ON project_deployments")
    op.execute("ALTER TABLE project_deployments NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE project_deployments DISABLE ROW LEVEL SECURITY")
    for column in ("status", "environment", "build_id", "project_id", "organisation_id"):
        op.drop_index(f"ix_project_deployments_{column}", table_name="project_deployments")
    op.drop_table("project_deployments")
