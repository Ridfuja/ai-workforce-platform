"""Make deployment rollback provider-confirmed and durable."""

import sqlalchemy as sa
from alembic import op

revision = "0019_deployment_rollback_state"
down_revision = "0018_project_deployments"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_constraint("ck_project_deployments_status", "project_deployments", type_="check")
    op.create_check_constraint(
        "ck_project_deployments_status",
        "project_deployments",
        "status IN ('queued', 'deploying', 'active', 'rolling_back', 'failed', 'rolled_back', 'cancelled')",
    )


def downgrade() -> None:
    op.execute("UPDATE project_deployments SET status = 'active' WHERE status = 'rolling_back'")
    op.drop_constraint("ck_project_deployments_status", "project_deployments", type_="check")
    op.create_check_constraint(
        "ck_project_deployments_status",
        "project_deployments",
        "status IN ('queued', 'deploying', 'active', 'failed', 'rolled_back', 'cancelled')",
    )
