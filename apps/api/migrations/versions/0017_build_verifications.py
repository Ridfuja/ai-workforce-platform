"""Add durable project build verification records."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0017_build_verifications"
down_revision = "0016_project_file_versions"
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB


def upgrade() -> None:
    op.create_table(
        "build_verifications",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("build_id", UUID, sa.ForeignKey("project_builds.id", ondelete="CASCADE"), nullable=False),
        sa.Column("command", JSONB, server_default=sa.text("'[]'::jsonb"), nullable=False),
        sa.Column("status", sa.String(32), server_default="queued", nullable=False),
        sa.Column("exit_code", sa.Integer, nullable=True),
        sa.Column("output", sa.Text, server_default="", nullable=False),
        sa.Column("error_category", sa.String(80), nullable=True),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by_user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.CheckConstraint(
            "status IN ('queued', 'running', 'passed', 'failed', 'cancelled')",
            name="ck_build_verifications_status",
        ),
    )
    op.create_index("ix_build_verifications_organisation_id", "build_verifications", ["organisation_id"])
    op.create_index("ix_build_verifications_build_id", "build_verifications", ["build_id"])
    op.create_index("ix_build_verifications_status", "build_verifications", ["status"])
    op.execute("ALTER TABLE build_verifications ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE build_verifications FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY build_verifications_organisation_policy ON build_verifications "
        "USING (organisation_id::text = current_setting('app.organisation_id', true)) "
        "WITH CHECK (organisation_id::text = current_setting('app.organisation_id', true))"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS build_verifications_organisation_policy ON build_verifications")
    op.execute("ALTER TABLE build_verifications NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE build_verifications DISABLE ROW LEVEL SECURITY")
    for column in ("status", "build_id", "organisation_id"):
        op.drop_index(f"ix_build_verifications_{column}", table_name="build_verifications")
    op.drop_table("build_verifications")
