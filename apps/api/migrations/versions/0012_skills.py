"""Add versioned skill registry records."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0012_skills"
down_revision = "0011_registries_execution"
branch_labels = None
depends_on = None

UUID = postgresql.UUID(as_uuid=True)
JSONB = postgresql.JSONB


def upgrade() -> None:
    op.execute(
        sa.text(
            "INSERT INTO permissions (key, name, description) VALUES "
            "('skills.manage', 'Manage skills', 'Create, validate, publish, and deactivate organisation skills.') "
            "ON CONFLICT (key) DO NOTHING"
        )
    )
    for role_key in ("platform_administrator", "organisation_owner", "organisation_administrator"):
        op.execute(
            sa.text(
                "INSERT INTO role_permissions (role_id, permission_id) "
                "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
                "WHERE r.key = :role_key AND p.key = 'skills.manage' "
                "ON CONFLICT (role_id, permission_id) DO NOTHING"
            ).bindparams(role_key=role_key)
        )
    op.create_table(
        "skills",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id", ondelete="CASCADE"), nullable=True),
        sa.Column("key", sa.String(160), nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text, server_default="", nullable=False),
        sa.Column("version", sa.Integer, server_default="1", nullable=False),
        sa.Column("status", sa.String(32), server_default="draft", nullable=False),
        sa.Column("visibility", sa.String(32), server_default="organisation", nullable=False),
        sa.Column("manifest", JSONB, server_default=sa.text("'{}'::jsonb"), nullable=False),
        sa.Column("instructions", sa.Text, nullable=False),
        sa.Column("package_digest", sa.String(128), nullable=False),
        sa.Column("storage_key", sa.String(512), nullable=True),
        sa.UniqueConstraint("organisation_id", "key", "version", name="uq_skills_scope_key_version"),
        sa.CheckConstraint(
            "status IN ('draft', 'validating', 'testing', 'approved', 'published', 'active', 'deactivated', 'archived')",
            name="ck_skills_status",
        ),
        sa.CheckConstraint("visibility IN ('global', 'organisation')", name="ck_skills_visibility"),
        sa.CheckConstraint("version > 0", name="ck_skills_version_positive"),
    )
    op.create_index("ix_skills_organisation_id", "skills", ["organisation_id"])
    op.create_index("ix_skills_status", "skills", ["status"])
    op.create_index("ix_skills_visibility", "skills", ["visibility"])
    op.execute("ALTER TABLE skills ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE skills FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY skills_visibility_policy ON skills "
        "USING (organisation_id IS NULL OR organisation_id::text = current_setting('app.organisation_id', true)) "
        "WITH CHECK (organisation_id IS NULL OR organisation_id::text = current_setting('app.organisation_id', true))"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS skills_visibility_policy ON skills")
    op.execute("ALTER TABLE skills NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE skills DISABLE ROW LEVEL SECURITY")
    op.drop_index("ix_skills_visibility", table_name="skills")
    op.drop_index("ix_skills_status", table_name="skills")
    op.drop_index("ix_skills_organisation_id", table_name="skills")
    op.drop_table("skills")
    op.execute(
        "DELETE FROM role_permissions WHERE permission_id IN "
        "(SELECT id FROM permissions WHERE key = 'skills.manage')"
    )
    op.execute("DELETE FROM permissions WHERE key = 'skills.manage'")
