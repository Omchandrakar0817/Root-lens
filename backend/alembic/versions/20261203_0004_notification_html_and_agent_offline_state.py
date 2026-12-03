"""Persist HTML notification bodies and standalone-agent offline state."""

from alembic import op
import sqlalchemy as sa

revision = "20261203_0004"
down_revision = "20261129_0003"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.__class__.__name__ == "MockConnection":
        op.add_column("notification_deliveries", sa.Column("html_body", sa.Text(), nullable=True))
        op.add_column("monitoring_agents", sa.Column("offline_since", sa.DateTime(timezone=True), nullable=True))
        return
    tables = set(sa.inspect(bind).get_table_names())
    if "notification_deliveries" in tables:
        columns = {column["name"] for column in sa.inspect(bind).get_columns("notification_deliveries")}
        if "html_body" not in columns:
            op.add_column("notification_deliveries", sa.Column("html_body", sa.Text(), nullable=True))
    if "monitoring_agents" in tables:
        columns = {column["name"] for column in sa.inspect(bind).get_columns("monitoring_agents")}
        if "offline_since" not in columns:
            op.add_column("monitoring_agents", sa.Column("offline_since", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    if bind.__class__.__name__ == "MockConnection":
        op.drop_column("monitoring_agents", "offline_since")
        op.drop_column("notification_deliveries", "html_body")
        return
    tables = set(sa.inspect(bind).get_table_names())
    if "monitoring_agents" in tables:
        columns = {column["name"] for column in sa.inspect(bind).get_columns("monitoring_agents")}
        if "offline_since" in columns:
            op.drop_column("monitoring_agents", "offline_since")
    if "notification_deliveries" in tables:
        columns = {column["name"] for column in sa.inspect(bind).get_columns("notification_deliveries")}
        if "html_body" in columns:
            op.drop_column("notification_deliveries", "html_body")
