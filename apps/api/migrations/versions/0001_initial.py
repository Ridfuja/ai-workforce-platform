"""Initial Phase 1 schema."""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_initial"
down_revision = None
branch_labels = None
depends_on = None
UUID = postgresql.UUID(as_uuid=True)


def uuid_default() -> sa.TextClause:
    return sa.text("gen_random_uuid()")


def timestamp_columns() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")
    op.create_table("users", sa.Column("id", UUID, primary_key=True, server_default=uuid_default()), sa.Column("email", sa.String(320), unique=True, nullable=False), sa.Column("password_hash", sa.String(255), nullable=False), sa.Column("display_name", sa.String(160), nullable=False), sa.Column("status", sa.String(32), server_default="active", nullable=False), *timestamp_columns())
    op.create_table("organisations", sa.Column("id", UUID, primary_key=True, server_default=uuid_default()), sa.Column("name", sa.String(160), nullable=False), sa.Column("slug", sa.String(160), unique=True, nullable=False), sa.Column("status", sa.String(32), server_default="active", nullable=False), *timestamp_columns())
    op.create_table("roles", sa.Column("id", UUID, primary_key=True, server_default=uuid_default()), sa.Column("key", sa.String(80), unique=True, nullable=False), sa.Column("name", sa.String(120), nullable=False))
    op.create_table("memberships", sa.Column("id", UUID, primary_key=True, server_default=uuid_default()), sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id"), nullable=False), sa.Column("user_id", UUID, sa.ForeignKey("users.id"), nullable=False), sa.Column("role_id", UUID, sa.ForeignKey("roles.id"), nullable=False), sa.Column("status", sa.String(32), server_default="active", nullable=False), sa.UniqueConstraint("organisation_id", "user_id"), *timestamp_columns())
    op.create_table("workspaces", sa.Column("id", UUID, primary_key=True, server_default=uuid_default()), sa.Column("key", sa.String(100), unique=True, nullable=False), sa.Column("name", sa.String(160), nullable=False), sa.Column("description", sa.Text, server_default="", nullable=False), sa.Column("is_active", sa.Boolean, server_default=sa.true(), nullable=False), *timestamp_columns())
    op.create_table("projects", sa.Column("id", UUID, primary_key=True, server_default=uuid_default()), sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id"), nullable=False), sa.Column("owner_user_id", UUID, sa.ForeignKey("users.id"), nullable=False), sa.Column("workspace_id", UUID, sa.ForeignKey("workspaces.id"), nullable=False), sa.Column("name", sa.String(160), nullable=False), sa.Column("description", sa.Text, server_default="", nullable=False), sa.Column("status", sa.String(32), server_default="active", nullable=False), sa.UniqueConstraint("organisation_id", "name"), *timestamp_columns())
    op.create_table("tasks", sa.Column("id", UUID, primary_key=True, server_default=uuid_default()), sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id"), nullable=False), sa.Column("project_id", UUID, sa.ForeignKey("projects.id"), nullable=False), sa.Column("creator_user_id", UUID, sa.ForeignKey("users.id"), nullable=False), sa.Column("title", sa.String(200), nullable=False), sa.Column("description", sa.Text, server_default="", nullable=False), sa.Column("status", sa.String(32), server_default="todo", nullable=False), sa.Column("priority", sa.String(32), server_default="normal", nullable=False), *timestamp_columns())
    op.create_table("auth_sessions", sa.Column("id", UUID, primary_key=True, server_default=uuid_default()), sa.Column("user_id", UUID, sa.ForeignKey("users.id"), nullable=False), sa.Column("token_hash", sa.String(128), unique=True, nullable=False), sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False), sa.Column("revoked_at", sa.DateTime(timezone=True)))
    op.create_table("audit_events", sa.Column("id", UUID, primary_key=True, server_default=uuid_default()), sa.Column("organisation_id", UUID, sa.ForeignKey("organisations.id")), sa.Column("actor_user_id", UUID, sa.ForeignKey("users.id")), sa.Column("event_type", sa.String(120), nullable=False), sa.Column("resource_type", sa.String(80), nullable=False), sa.Column("resource_id", sa.String(120), nullable=False), sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False))
    for table, column in [("memberships", "organisation_id"), ("projects", "organisation_id"), ("tasks", "organisation_id"), ("auth_sessions", "user_id")]:
        op.create_index(f"ix_{table}_{column}", table, [column])
    op.create_index("ix_tasks_status", "tasks", ["status"])
    op.create_index("ix_audit_events_event_type", "audit_events", ["event_type"])
    for key, name in [("platform_administrator", "Platform Administrator"), ("organisation_owner", "Organisation Owner"), ("organisation_administrator", "Organisation Administrator"), ("manager", "Manager"), ("standard_user", "Standard User")]:
        op.execute(sa.text("INSERT INTO roles (key, name) VALUES (:key, :name) ON CONFLICT (key) DO NOTHING").bindparams(key=key, name=name))
    for key, name, description in [
        ("website-app-creation", "Website and App Creation", "Build websites and applications from business requirements."),
        ("lead-generation-sales", "Lead Generation and Sales", "Research, qualify, and prepare sales workflows."),
        ("project-task-management", "Project and Task Management", "Plan, track, and report on organizational work."),
        ("business-intelligence-analytics", "Business Intelligence and Analytics", "Analyze data and generate business insight."),
        ("marketing-content-studio", "Marketing and Content Studio", "Plan and produce marketing and content deliverables."),
        ("business-operations-documents", "Business Operations and Documents", "Create, analyze, and manage business documents."),
    ]:
        op.execute(sa.text("INSERT INTO workspaces (key, name, description) VALUES (:key, :name, :description) ON CONFLICT (key) DO NOTHING").bindparams(key=key, name=name, description=description))


def downgrade() -> None:
    for table in ["audit_events", "auth_sessions", "tasks", "projects", "workspaces", "memberships", "roles", "organisations", "users"]:
        op.drop_table(table)
