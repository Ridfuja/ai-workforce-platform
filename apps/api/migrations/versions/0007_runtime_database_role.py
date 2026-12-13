"""Create the non-bypass role used by application connections."""
import os
import re

import sqlalchemy as sa
from alembic import op


revision = "0007_runtime_database_role"
down_revision = "0006_tenant_context_rls"
branch_labels = None
depends_on = None

ROLE_NAME = os.getenv("APP_DATABASE_USER", "app_runtime")
ROLE_PASSWORD = os.getenv("APP_DATABASE_PASSWORD", "local-runtime-password")


def _quoted_identifier(value: str) -> str:
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value):
        raise RuntimeError("APP_DATABASE_USER must be a simple PostgreSQL role name")
    return f'"{value}"'


def _quoted_literal(bind, value: str) -> str:
    return bind.execute(sa.text("SELECT quote_literal(:value)"), {"value": value}).scalar_one()


def upgrade() -> None:
    bind = op.get_bind()
    role = _quoted_identifier(ROLE_NAME)
    password = _quoted_literal(bind, ROLE_PASSWORD)
    role_exists = bind.execute(
        sa.text("SELECT 1 FROM pg_roles WHERE rolname = :role_name"),
        {"role_name": ROLE_NAME},
    ).first()

    if role_exists is None:
        bind.execute(
            sa.text(
                f"CREATE ROLE {role} LOGIN PASSWORD {password} "
                "NOSUPERUSER NOBYPASSRLS"
            )
        )
    else:
        bind.execute(
            sa.text(
                f"ALTER ROLE {role} LOGIN PASSWORD {password} "
                "NOSUPERUSER NOBYPASSRLS"
            )
        )

    bind.execute(sa.text(f"GRANT USAGE ON SCHEMA public TO {role}"))
    bind.execute(
        sa.text(
            f"GRANT SELECT, INSERT, UPDATE, DELETE, REFERENCES "
            f"ON ALL TABLES IN SCHEMA public TO {role}"
        )
    )
    bind.execute(
        sa.text(
            f"ALTER DEFAULT PRIVILEGES IN SCHEMA public "
            f"GRANT SELECT, INSERT, UPDATE, DELETE, REFERENCES ON TABLES TO {role}"
        )
    )


def downgrade() -> None:
    bind = op.get_bind()
    role = _quoted_identifier(ROLE_NAME)
    bind.execute(sa.text(f"REVOKE ALL ON ALL TABLES IN SCHEMA public FROM {role}"))
    bind.execute(sa.text(f"REVOKE USAGE ON SCHEMA public FROM {role}"))
    bind.execute(sa.text(f"DROP ROLE IF EXISTS {role}"))
