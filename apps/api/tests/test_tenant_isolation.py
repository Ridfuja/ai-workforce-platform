import os
from uuid import uuid4

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine


DATABASE_URL = os.getenv("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL is required for PostgreSQL tests")


async def _enter_non_bypass_role(connection) -> None:
    """Ensure the policy assertions run as a role that cannot bypass RLS."""
    role_is_privileged = (
        await connection.execute(
            text(
                "SELECT rolsuper OR rolbypassrls "
                "FROM pg_roles WHERE rolname = current_user"
            )
        )
    ).scalar_one()
    if not role_is_privileged:
        return

    role_name = f"rls_test_{uuid4().hex}"
    quoted_role = '"' + role_name + '"'
    await connection.execute(
        text(f"CREATE ROLE {quoted_role} NOLOGIN NOSUPERUSER NOBYPASSRLS")
    )
    await connection.execute(text(f"GRANT USAGE ON SCHEMA public TO {quoted_role}"))
    for table in ("organisations", "users", "workspaces", "projects"):
        await connection.execute(
            text(
                f"GRANT SELECT, INSERT, UPDATE, DELETE, REFERENCES "
                f"ON TABLE {table} TO {quoted_role}"
            )
        )
    await connection.execute(text(f"SET LOCAL ROLE {quoted_role}"))


async def test_required_tenant_tables_have_forced_rls() -> None:
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as connection:
        rows = (
            await connection.execute(
                text(
                    "SELECT relname, relrowsecurity, relforcerowsecurity "
                    "FROM pg_class "
                    "WHERE relname IN ('memberships', 'projects', 'tasks', 'audit_events')"
                ),
            )
        ).all()
        assert {
            (name, row_security, force_row_security)
            for name, row_security, force_row_security in rows
        } == {
            ("memberships", True, True),
            ("projects", True, True),
            ("tasks", True, True),
            ("audit_events", True, True),
        }
    await engine.dispose()


async def test_rls_blocks_cross_organisation_reads_and_writes() -> None:
    engine = create_async_engine(DATABASE_URL)
    organisation_a = uuid4()
    organisation_b = uuid4()
    user_id = uuid4()
    project_a = uuid4()
    project_b = uuid4()

    async with engine.connect() as connection:
        transaction = await connection.begin()
        try:
            await connection.execute(
                text(
                    "INSERT INTO organisations (id, name, slug) "
                    "VALUES (:id, :name, :slug), (:id_b, :name_b, :slug_b)"
                ),
                {
                    "id": organisation_a,
                    "name": "Isolation A",
                    "slug": f"isolation-a-{organisation_a}",
                    "id_b": organisation_b,
                    "name_b": "Isolation B",
                    "slug_b": f"isolation-b-{organisation_b}",
                },
            )
            await connection.execute(
                text(
                    "INSERT INTO users (id, email, password_hash, display_name) "
                    "VALUES (:id, :email, :password_hash, :display_name)"
                ),
                {
                    "id": user_id,
                    "email": f"isolation-{user_id}@example.test",
                    "password_hash": "test-hash",
                    "display_name": "Isolation Test",
                },
            )
            workspace_id = (
                await connection.execute(text("SELECT id FROM workspaces LIMIT 1"))
            ).scalar_one()

            # The default PostgreSQL bootstrap login is often a superuser.
            # RLS cannot protect a superuser, so exercise the policies as the
            # non-bypass runtime role the application must use in deployment.
            await _enter_non_bypass_role(connection)

            for organisation_id, project_id, name in (
                (organisation_a, project_a, "Project A"),
                (organisation_b, project_b, "Project B"),
            ):
                await connection.execute(
                    text("SELECT set_config('app.organisation_id', :organisation_id, true)"),
                    {"organisation_id": str(organisation_id)},
                )
                await connection.execute(
                    text(
                        "INSERT INTO projects "
                        "(id, organisation_id, owner_user_id, workspace_id, name) "
                        "VALUES (:id, :organisation_id, :user_id, :workspace_id, :name)"
                    ),
                    {
                        "id": project_id,
                        "organisation_id": organisation_id,
                        "user_id": user_id,
                        "workspace_id": workspace_id,
                        "name": name,
                    },
                )

            await connection.execute(
                text("SELECT set_config('app.organisation_id', :organisation_id, true)"),
                {"organisation_id": str(organisation_a)},
            )
            visible_ids = {
                row[0]
                for row in (
                    await connection.execute(text("SELECT id FROM projects"))
                ).all()
            }
            assert visible_ids == {project_a}

            update_result = await connection.execute(
                text("UPDATE projects SET name = 'tampered' WHERE id = :project_id"),
                {"project_id": project_b},
            )
            assert update_result.rowcount == 0

            with pytest.raises(DBAPIError):
                await connection.execute(
                    text(
                        "INSERT INTO projects "
                        "(id, organisation_id, owner_user_id, workspace_id, name) "
                        "VALUES (:id, :organisation_id, :user_id, :workspace_id, :name)"
                    ),
                    {
                        "id": uuid4(),
                        "organisation_id": organisation_b,
                        "user_id": user_id,
                        "workspace_id": workspace_id,
                        "name": "Cross-tenant insert",
                    },
                )
        finally:
            await transaction.rollback()
    await engine.dispose()
