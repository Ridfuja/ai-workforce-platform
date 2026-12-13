"""Add queued project builds and generated file manifests."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0015_project_builds"
down_revision = "0014_project_briefs"
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)


def _tenant(name: str, columns: list[sa.Column], indexes: list[str]) -> None:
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
    _tenant(
        "project_builds",
        [
            sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("project_id", UUID, sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
            sa.Column("brief_id", UUID, sa.ForeignKey("project_briefs.id"), nullable=False),
            sa.Column("created_by_user_id", UUID, sa.ForeignKey("users.id"), nullable=False),
            sa.Column("revision", sa.Integer, server_default="1", nullable=False),
            sa.Column("status", sa.String(32), server_default="queued", nullable=False),
            sa.Column("provider_key", sa.String(80), nullable=True),
            sa.Column("model_key", sa.String(160), nullable=True),
            sa.Column("error_message", sa.Text, nullable=True),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.UniqueConstraint("project_id", "revision", name="uq_project_builds_project_revision"),
            sa.CheckConstraint("revision > 0", name="ck_project_builds_revision_positive"),
            sa.CheckConstraint("status IN ('queued', 'generating', 'ready', 'failed', 'cancelled')", name="ck_project_builds_status"),
        ],
        ["organisation_id", "project_id", "brief_id", "status"],
    )
    _tenant(
        "project_files",
        [
            sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
            sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=False),
            sa.Column("build_id", UUID, sa.ForeignKey("project_builds.id", ondelete="CASCADE"), nullable=False),
            sa.Column("path", sa.String(512), nullable=False),
            sa.Column("storage_key", sa.String(512), nullable=False),
            sa.Column("content_type", sa.String(160), server_default="application/octet-stream", nullable=False),
            sa.Column("size_bytes", sa.Integer, server_default="0", nullable=False),
            sa.Column("sha256", sa.String(64), nullable=False),
            sa.UniqueConstraint("build_id", "path", name="uq_project_files_build_path"),
        ],
        ["organisation_id", "build_id"],
    )


def downgrade() -> None:
    for name, indexes in {"project_files": ["organisation_id", "build_id"], "project_builds": ["organisation_id", "project_id", "brief_id", "status"]}.items():
        op.execute(f"DROP POLICY IF EXISTS {name}_organisation_policy ON {name}")
        op.execute(f"ALTER TABLE {name} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {name} DISABLE ROW LEVEL SECURITY")
        for column in indexes:
            op.drop_index(f"ix_{name}_{column}", table_name=name)
        op.drop_table(name)
