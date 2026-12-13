import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


DATABASE_URL = os.getenv("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL is required for PostgreSQL tests")


async def test_approval_tables_are_tenant_scoped_and_status_constrained() -> None:
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as connection:
        rows = (
            await connection.execute(
                text(
                    "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
                    "WHERE relname IN ('approvals', 'approval_events')"
                )
            )
        ).all()
        assert set(rows) == {
            ("approvals", True, True),
            ("approval_events", True, True),
        }
        foreign_keys = {
            row[0]
            for row in (
                await connection.execute(
                    text(
                        "SELECT conname FROM pg_constraint "
                        "WHERE conrelid = 'approvals'::regclass AND contype = 'f'"
                    )
                )
            ).all()
        }
        assert {
            "approvals_organisation_id_fkey",
            "approvals_task_id_fkey",
            "approvals_plan_step_id_fkey",
        } <= foreign_keys
        assert (
            await connection.execute(
                text(
                    "SELECT 1 FROM pg_constraint "
                    "WHERE conname = 'ck_approvals_status'"
                )
            )
        ).scalar_one() == 1
    await engine.dispose()
