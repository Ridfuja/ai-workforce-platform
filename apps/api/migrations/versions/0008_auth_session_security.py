"""Add refresh-session family tracking and replay metadata."""
import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0008_auth_session_security"
down_revision = "0007_runtime_database_role"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Authentication events are global and do not have an organisation yet.
    # Keep tenant-scoped events protected while allowing those global records.
    op.execute("DROP POLICY IF EXISTS audit_events_organisation_policy ON audit_events")
    op.execute(
        "CREATE POLICY audit_events_organisation_policy ON audit_events "
        "USING (organisation_id IS NULL OR organisation_id::text = current_setting('app.organisation_id', true)) "
        "WITH CHECK (organisation_id IS NULL OR organisation_id::text = current_setting('app.organisation_id', true))"
    )
    op.add_column(
        "auth_sessions",
        sa.Column(
            "family_id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
    )
    op.add_column("auth_sessions", sa.Column("replaced_by_token_hash", sa.String(128), nullable=True))
    op.add_column("auth_sessions", sa.Column("revoked_reason", sa.String(64), nullable=True))
    op.create_index("ix_auth_sessions_family_id", "auth_sessions", ["family_id"])


def downgrade() -> None:
    op.drop_index("ix_auth_sessions_family_id", table_name="auth_sessions")
    op.drop_column("auth_sessions", "revoked_reason")
    op.drop_column("auth_sessions", "replaced_by_token_hash")
    op.drop_column("auth_sessions", "family_id")
    op.execute("DROP POLICY IF EXISTS audit_events_organisation_policy ON audit_events")
    op.execute(
        "CREATE POLICY audit_events_organisation_policy ON audit_events "
        "USING (organisation_id::text = current_setting('app.organisation_id', true)) "
        "WITH CHECK (organisation_id::text = current_setting('app.organisation_id', true))"
    )
