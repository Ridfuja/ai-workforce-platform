"""Add durable build execution state and cancellation metadata."""
import sqlalchemy as sa
from alembic import op

revision = "0020_build_execution_state"
down_revision = "0019_deployment_rollback_state"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("project_builds", sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False))
    op.add_column("project_builds", sa.Column("max_attempts", sa.Integer(), server_default="3", nullable=False))
    op.add_column("project_builds", sa.Column("progress_percent", sa.Integer(), server_default="0", nullable=False))
    op.add_column("project_builds", sa.Column("cancel_requested_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("project_builds", sa.Column("started_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("project_builds", sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True))
    op.create_check_constraint(
        "ck_project_builds_attempts_valid",
        "project_builds",
        "attempt_count >= 0 AND max_attempts BETWEEN 1 AND 10",
    )
    op.create_check_constraint(
        "ck_project_builds_progress_valid",
        "project_builds",
        "progress_percent BETWEEN 0 AND 100",
    )


def downgrade() -> None:
    op.drop_constraint("ck_project_builds_progress_valid", "project_builds", type_="check")
    op.drop_constraint("ck_project_builds_attempts_valid", "project_builds", type_="check")
    for column in ("completed_at", "started_at", "cancel_requested_at", "progress_percent", "max_attempts", "attempt_count"):
        op.drop_column("project_builds", column)
