"""Add the named role-permission uniqueness constraint."""
from alembic import op
import sqlalchemy as sa

revision = "0004_role_perm_uq"
down_revision = "0003_permissions"
branch_labels = None
depends_on = None


CONSTRAINT_NAME = "uq_role_permissions_role_permission"


def upgrade() -> None:
    existing_constraint = op.get_bind().execute(
        sa.text(
            "SELECT 1 FROM pg_constraint "
            "WHERE conname = :name AND conrelid = 'role_permissions'::regclass "
            "AND contype IN ('p', 'u')"
        ).bindparams(name=CONSTRAINT_NAME)
    ).first()
    if existing_constraint is not None:
        return

    duplicate = op.get_bind().execute(
        sa.text(
            "SELECT role_id, permission_id, count(*) AS duplicate_count "
            "FROM role_permissions "
            "GROUP BY role_id, permission_id "
            "HAVING count(*) > 1 "
            "LIMIT 1"
        )
    ).first()
    if duplicate is not None:
        raise RuntimeError(
            "Cannot add role-permission uniqueness constraint: duplicate rows exist "
            f"for role_id={duplicate.role_id}, permission_id={duplicate.permission_id} "
            f"(count={duplicate.duplicate_count})."
        )

    op.create_unique_constraint(
        CONSTRAINT_NAME,
        "role_permissions",
        ["role_id", "permission_id"],
    )


def downgrade() -> None:
    op.drop_constraint(CONSTRAINT_NAME, "role_permissions", type_="unique")
