"""Ensure role-permission uniqueness is represented by a named constraint."""
from alembic import op
import sqlalchemy as sa

revision = "0005_role_perm_unique"
down_revision = "0004_role_perm_uq"
branch_labels = None
depends_on = None


CONSTRAINT_NAME = "uq_role_permissions_role_permission_unique"


def upgrade() -> None:
    bind = op.get_bind()
    existing_constraint = bind.execute(
        sa.text(
            "SELECT 1 FROM pg_constraint "
            "WHERE conrelid = 'role_permissions'::regclass "
            "AND conname = :name AND contype = 'u'"
        ).bindparams(name=CONSTRAINT_NAME)
    ).first()
    if existing_constraint is not None:
        return

    duplicate = bind.execute(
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
