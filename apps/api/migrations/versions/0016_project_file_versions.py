"""Add version history for generated project files."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0016_project_file_versions"
down_revision = "0015_project_builds"
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "project_file_versions",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
        sa.Column("file_id", UUID, sa.ForeignKey("project_files.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version", sa.Integer, nullable=False),
        sa.Column("storage_key", sa.String(512), nullable=False),
        sa.Column("content_type", sa.String(160), server_default="text/plain; charset=utf-8", nullable=False),
        sa.Column("size_bytes", sa.Integer, server_default="0", nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("created_by_user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("file_id", "version", name="uq_project_file_versions_file_version"),
    )
    op.create_index("ix_project_file_versions_organisation_id", "project_file_versions", ["organisation_id"])
    op.create_index("ix_project_file_versions_file_id", "project_file_versions", ["file_id"])
    op.execute("ALTER TABLE project_file_versions ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE project_file_versions FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY project_file_versions_organisation_policy ON project_file_versions "
        "USING (organisation_id::text = current_setting('app.organisation_id', true)) "
        "WITH CHECK (organisation_id::text = current_setting('app.organisation_id', true))"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS project_file_versions_organisation_policy ON project_file_versions")
    op.execute("ALTER TABLE project_file_versions NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE project_file_versions DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_project_file_versions_file_id", table_name="project_file_versions")
    op.drop_index("ix_project_file_versions_organisation_id", table_name="project_file_versions")
    op.drop_table("project_file_versions")
