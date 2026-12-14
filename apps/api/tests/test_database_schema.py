import os
from uuid import uuid4

import pytest
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import create_async_engine


DATABASE_URL = os.getenv("DATABASE_URL")
pytestmark = pytest.mark.skipif(not DATABASE_URL, reason="DATABASE_URL is required for PostgreSQL tests")


async def test_required_tables_and_indexes_exist() -> None:
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as connection:
        version = (await connection.execute(text("SELECT version_num FROM alembic_version"))).scalar_one()
        assert version == "0020_build_execution_state"

        tables = await connection.run_sync(lambda sync: set(inspect(sync).get_table_names()))
        assert {
            "users",
            "organisations",
            "roles",
            "permissions",
            "role_permissions",
            "memberships",
            "workspaces",
            "projects",
            "tasks",
            "auth_sessions",
            "audit_events",
            "skills",
            "skill_assignments",
            "skill_test_runs",
            "project_briefs",
            "project_builds",
            "project_files",
            "project_file_versions",
            "build_verifications",
            "project_deployments",
        } <= tables

        build_columns = await connection.run_sync(
            lambda sync: {item["name"] for item in inspect(sync).get_columns("project_builds")}
        )
        assert {
            "attempt_count",
            "max_attempts",
            "progress_percent",
            "cancel_requested_at",
            "started_at",
            "completed_at",
        } <= build_columns
        build_checks = await connection.run_sync(
            lambda sync: {item["name"] for item in inspect(sync).get_check_constraints("project_builds")}
        )
        assert {"ck_project_builds_attempts_valid", "ck_project_builds_progress_valid"} <= build_checks

        indexes = await connection.run_sync(
            lambda sync: {item["name"] for item in inspect(sync).get_indexes("role_permissions")}
        )
        assert {"ix_role_permissions_role_id", "ix_role_permissions_permission_id"} <= indexes

        version_indexes = await connection.run_sync(
            lambda sync: {item["name"] for item in inspect(sync).get_indexes("project_file_versions")}
        )
        assert {"ix_project_file_versions_organisation_id", "ix_project_file_versions_file_id"} <= version_indexes
        version_constraints = await connection.run_sync(
            lambda sync: {item["name"] for item in inspect(sync).get_unique_constraints("project_file_versions")}
        )
        assert "uq_project_file_versions_file_version" in version_constraints

        named_unique_constraint = (
            await connection.execute(
                text(
                    "SELECT EXISTS ("
                    "  SELECT 1 FROM pg_constraint "
                    "  WHERE conrelid = 'role_permissions'::regclass "
                    "    AND conname = 'uq_role_permissions_role_permission_unique' "
                    "    AND contype = 'u' "
                    "    AND pg_get_constraintdef(oid) = 'UNIQUE (role_id, permission_id)'"
                    ")"
                )
            )
        ).scalar_one()
        assert named_unique_constraint is True

        foreign_keys = await connection.run_sync(
            lambda sync: {
                (item["referred_table"], tuple(item["constrained_columns"]))
                for item in inspect(sync).get_foreign_keys("role_permissions")
            }
        )
        assert {
            ("roles", ("role_id",)),
            ("permissions", ("permission_id",)),
        } <= foreign_keys
    await engine.dispose()


async def test_seed_data_and_role_permission_relationships_exist() -> None:
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as connection:
        role_count = (await connection.execute(text("SELECT count(*) FROM roles"))).scalar_one()
        workspace_count = (await connection.execute(text("SELECT count(*) FROM workspaces"))).scalar_one()
        permission_count = (await connection.execute(text("SELECT count(*) FROM permissions"))).scalar_one()
        assignment_count = (await connection.execute(text("SELECT count(*) FROM role_permissions"))).scalar_one()
        assert role_count == 5
        assert workspace_count == 6
        assert permission_count == 11
        assert assignment_count == 44

        workspace_keys = {
            row[0]
            for row in (await connection.execute(text("SELECT key FROM workspaces"))).all()
        }
        assert workspace_keys == {
            "website-app-creation",
            "lead-generation-sales",
            "project-task-management",
            "business-intelligence-analytics",
            "marketing-content-studio",
            "business-operations-documents",
        }

        permission_keys = {
            row[0]
            for row in (await connection.execute(text("SELECT key FROM permissions"))).all()
        }
        assert permission_keys == {
            "workspaces.read",
            "projects.read",
            "projects.create",
            "projects.update",
            "projects.delete",
            "tasks.read",
            "tasks.create",
            "tasks.update",
            "tasks.delete",
            "memberships.manage",
            "skills.manage",
        }

        role_assignment_counts = {
            row[0]: row[1]
            for row in (
                await connection.execute(
                    text(
                        "SELECT r.key, count(rp.permission_id) "
                        "FROM roles r LEFT JOIN role_permissions rp ON rp.role_id = r.id "
                        "GROUP BY r.key"
                    )
                )
            ).all()
        }
        assert role_assignment_counts == {
            "platform_administrator": 11,
            "organisation_owner": 11,
            "organisation_administrator": 10,
            "manager": 7,
            "standard_user": 5,
        }
    await engine.dispose()


async def test_role_permission_foreign_keys_and_uniqueness_are_enforced() -> None:
    engine = create_async_engine(DATABASE_URL)
    async with engine.connect() as connection:
        role_id, permission_id = (
            await connection.execute(text("SELECT role_id, permission_id FROM role_permissions LIMIT 1"))
        ).one()
        await connection.rollback()
        with pytest.raises(IntegrityError):
            async with connection.begin():
                await connection.execute(
                    text(
                        "INSERT INTO role_permissions (role_id, permission_id) "
                        "VALUES (:role_id, :permission_id)"
                    ),
                    {"role_id": role_id, "permission_id": permission_id},
                )

        with pytest.raises(IntegrityError):
            async with connection.begin():
                await connection.execute(
                    text(
                        "INSERT INTO role_permissions (role_id, permission_id) "
                        "VALUES (:role_id, :permission_id)"
                    ),
                    {"role_id": uuid4(), "permission_id": permission_id},
                )
    await engine.dispose()
