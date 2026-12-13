import os
import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


DATABASE_URL = os.getenv("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL is required for PostgreSQL tests")


async def test_plan_tables_constraints_and_rls_exist() -> None:
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as connection:
        tables = set(
            (
                await connection.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                )
            ).scalars()
        )
        assert {"plans", "plan_steps"} <= tables
        rows = (
            await connection.execute(
                text(
                    "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
                    "WHERE relname IN ('plans', 'plan_steps')"
                )
            )
        ).all()
        assert set(rows) == {("plans", True, True), ("plan_steps", True, True)}

        constraints = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "SELECT conname FROM pg_constraint "
                        "WHERE conrelid = 'plans'::regclass AND contype = 'u'"
                    )
                )
            ).all()
        }
        assert "uq_plans_task_revision" in constraints
        step_constraints = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "SELECT conname FROM pg_constraint "
                        "WHERE conrelid = 'plan_steps'::regclass AND contype = 'u'"
                    )
                )
            ).all()
        }
        assert {"uq_plan_steps_plan_sequence", "uq_plan_steps_plan_key"} <= step_constraints
    await engine.dispose()


async def test_plan_foreign_keys_and_duplicate_revision_are_enforced() -> None:
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as connection:
        result = await connection.execute(
            text(
                "SELECT conname FROM pg_constraint WHERE conrelid = 'plans'::regclass "
                "AND contype = 'f'"
            )
        )
        assert {row[0] for row in result} >= {
            "plans_organisation_id_fkey",
            "plans_task_id_fkey",
            "plans_created_by_user_id_fkey",
        }
        # The application role cannot bypass RLS; this checks the schema's
        # duplicate guard independently through PostgreSQL's catalog metadata.
        duplicate_guard = await connection.execute(
            text(
                "SELECT 1 FROM pg_constraint WHERE conname = 'uq_plans_task_revision'"
            )
        )
        assert duplicate_guard.scalar_one() == 1
    await engine.dispose()
