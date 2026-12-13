"""Apply RLS to membership records using the authenticated user context."""
from alembic import op

revision = "0006_tenant_context_rls"
down_revision = "0005_role_perm_unique"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("ALTER TABLE memberships ENABLE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE memberships FORCE ROW LEVEL SECURITY")
    op.execute(
        "CREATE POLICY memberships_user_policy ON memberships "
        "USING (user_id::text = current_setting('app.user_id', true)) "
        "WITH CHECK (user_id::text = current_setting('app.user_id', true))"
    )


def downgrade() -> None:
    op.execute("DROP POLICY IF EXISTS memberships_user_policy ON memberships")
    op.execute("ALTER TABLE memberships NO FORCE ROW LEVEL SECURITY")
    op.execute("ALTER TABLE memberships DISABLE ROW LEVEL SECURITY")
