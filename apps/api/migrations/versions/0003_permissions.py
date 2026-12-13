"""Add global permissions and role-permission assignments."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003_permissions"
down_revision = "0002_rls"
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)


def upgrade() -> None:
    op.create_table(
        "permissions",
        sa.Column("id", UUID, primary_key=True, server_default=sa.text("gen_random_uuid()")),
        sa.Column("key", sa.String(120), unique=True, nullable=False),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("description", sa.Text, server_default="", nullable=False),
    )
    op.create_table(
        "role_permissions",
        sa.Column("role_id", UUID, sa.ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
        sa.Column(
            "permission_id",
            UUID,
            sa.ForeignKey("permissions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.UniqueConstraint("role_id", "permission_id", name="uq_role_permissions_role_permission"),
    )
    op.create_index("ix_role_permissions_role_id", "role_permissions", ["role_id"])
    op.create_index("ix_role_permissions_permission_id", "role_permissions", ["permission_id"])

    permissions = [
        ("workspaces.read", "Read workspaces", "View enabled workspace definitions."),
        ("projects.read", "Read projects", "View organisation projects."),
        ("projects.create", "Create projects", "Create projects for an organisation."),
        ("projects.update", "Update projects", "Update organisation project details."),
        ("projects.delete", "Delete projects", "Delete organisation projects."),
        ("tasks.read", "Read tasks", "View organisation tasks."),
        ("tasks.create", "Create tasks", "Create tasks in organisation projects."),
        ("tasks.update", "Update tasks", "Update organisation task details."),
        ("tasks.delete", "Delete tasks", "Delete organisation tasks."),
        ("memberships.manage", "Manage memberships", "Manage organisation membership and roles."),
    ]
    for key, name, description in permissions:
        op.execute(
            sa.text(
                "INSERT INTO permissions (key, name, description) VALUES (:key, :name, :description) "
                "ON CONFLICT (key) DO NOTHING"
            ).bindparams(key=key, name=name, description=description)
        )

    role_permissions = {
        "platform_administrator": [key for key, _, _ in permissions],
        "organisation_owner": [key for key, _, _ in permissions],
        "organisation_administrator": [key for key, _, _ in permissions if key != "projects.delete"],
        "manager": [key for key, _, _ in permissions if key.endswith(".read") or key.endswith(".create") or key.endswith(".update")],
        "standard_user": ["workspaces.read", "projects.read", "tasks.read", "tasks.create", "tasks.update"],
    }
    for role_key, permission_keys in role_permissions.items():
        for permission_key in permission_keys:
            op.execute(
                sa.text(
                    "INSERT INTO role_permissions (role_id, permission_id) "
                    "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
                    "WHERE r.key = :role_key AND p.key = :permission_key "
                    "ON CONFLICT (role_id, permission_id) DO NOTHING"
                ).bindparams(role_key=role_key, permission_key=permission_key)
            )


def downgrade() -> None:
    op.drop_index("ix_role_permissions_permission_id", table_name="role_permissions")
    op.drop_index("ix_role_permissions_role_id", table_name="role_permissions")
    op.drop_table("role_permissions")
    op.drop_table("permissions")
