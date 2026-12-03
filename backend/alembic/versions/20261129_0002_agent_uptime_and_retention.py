"""Add host uptime and efficient agent-metric retention index."""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0002"
down_revision = "20261117_0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.__class__.__name__ == "MockConnection":
        return
    columns = {column["name"] for column in sa.inspect(bind).get_columns("agent_metrics")}
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("agent_metrics")}
    if "uptime_seconds" not in columns:
        op.add_column("agent_metrics", sa.Column("uptime_seconds", sa.Integer(), nullable=True))
    if "ix_agent_metrics_recorded_at" not in indexes:
        op.create_index("ix_agent_metrics_recorded_at", "agent_metrics", ["recorded_at"])


def downgrade() -> None:
    bind = op.get_bind()
    if bind.__class__.__name__ == "MockConnection":
        return
    columns = {column["name"] for column in sa.inspect(bind).get_columns("agent_metrics")}
    indexes = {index["name"] for index in sa.inspect(bind).get_indexes("agent_metrics")}
    if "ix_agent_metrics_recorded_at" in indexes:
        op.drop_index("ix_agent_metrics_recorded_at", table_name="agent_metrics")
    if "uptime_seconds" in columns:
        op.drop_column("agent_metrics", "uptime_seconds")