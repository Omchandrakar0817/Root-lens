"""Add durable SMTP notification delivery records."""

from alembic import op
import sqlalchemy as sa

revision = "20261129_0003"
down_revision = "20261129_0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.__class__.__name__ == "MockConnection":
        bind = None
        uuid_type = sa.dialects.postgresql.UUID(as_uuid=True)
    else:
        tables = set(sa.inspect(bind).get_table_names())
        if "notification_deliveries" in tables:
            return
        uuid_type = sa.dialects.postgresql.UUID(as_uuid=True) if bind.dialect.name == "postgresql" else sa.String(length=36)
    op.create_table(
        "notification_deliveries",
        sa.Column("id", uuid_type, nullable=False),
        sa.Column("user_id", uuid_type, nullable=False),
        sa.Column("incident_id", uuid_type, nullable=True),
        sa.Column("agent_id", uuid_type, nullable=True),
        sa.Column("website_id", uuid_type, nullable=True),
        sa.Column("event_key", sa.String(length=160), nullable=False),
        sa.Column("event_type", sa.String(length=40), nullable=False),
        sa.Column("subject", sa.String(length=300), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=20), nullable=False, server_default="pending"),
        sa.Column("attempt_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "event_key", name="uq_notification_user_event"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["incident_id"], ["incidents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["agent_id"], ["monitoring_agents.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["website_id"], ["websites.id"], ondelete="SET NULL"),
    )
    op.create_index("ix_notification_delivery_queue", "notification_deliveries", ["status", "next_attempt_at"])


def downgrade() -> None:
    bind = op.get_bind()
    if bind.__class__.__name__ == "MockConnection":
        op.drop_index("ix_notification_delivery_queue", table_name="notification_deliveries")
        op.drop_table("notification_deliveries")
        return
    if "notification_deliveries" in set(sa.inspect(bind).get_table_names()):
        op.drop_index("ix_notification_delivery_queue", table_name="notification_deliveries")
        op.drop_table("notification_deliveries")
