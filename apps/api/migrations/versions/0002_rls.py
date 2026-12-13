"""Add default-deny tenant policies for core work records."""
from alembic import op

revision = "0002_rls"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("projects", "tasks", "audit_events"):
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} FORCE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY {table}_organisation_policy ON {table} "
            "USING (organisation_id::text = current_setting('app.organisation_id', true)) "
            "WITH CHECK (organisation_id::text = current_setting('app.organisation_id', true))"
        )


def downgrade() -> None:
    for table in ("projects", "tasks", "audit_events"):
        op.execute(f"DROP POLICY IF EXISTS {table}_organisation_policy ON {table}")
        op.execute(f"ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY")
        op.execute(f"ALTER TABLE {table} DISABLE ROW LEVEL SECURITY")
