import os

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine


DATABASE_URL = os.getenv("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL is required for PostgreSQL tests")


async def test_execution_and_tool_registry_tables_exist() -> None:
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as connection:
        tables = set(
            (
                await connection.execute(
                    text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'")
                )
            ).scalars()
        )
        assert {"agents", "tools", "tool_permissions", "execution_runs", "execution_events"} <= tables
        rows = (
            await connection.execute(
                text(
                    "SELECT relname, relrowsecurity, relforcerowsecurity FROM pg_class "
                    "WHERE relname IN ('tool_permissions', 'execution_runs', 'execution_events')"
                )
            )
        ).all()
        assert set(rows) == {
            ("tool_permissions", True, True),
            ("execution_runs", True, True),
            ("execution_events", True, True),
        }
    await engine.dispose()
