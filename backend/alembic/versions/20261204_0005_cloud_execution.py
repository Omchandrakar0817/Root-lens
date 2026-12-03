"""Persist cloud scheduler leases and durable execution claims."""

from alembic import op
import sqlalchemy as sa

revision = "20261204_0005"
down_revision = "20261203_0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.__class__.__name__ == "MockConnection":
        _upgrade_without_inspection()
        return

    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "scan_jobs" in tables:
        columns = {column["name"] for column in inspector.get_columns("scan_jobs")}
        for name, column in (
            ("next_attempt_at", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True)),
            ("locked_until", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True)),
            ("lease_token", sa.Column("lease_token", sa.String(length=64), nullable=True)),
            ("attempt_count", sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False)),
        ):
            if name not in columns:
                op.add_column("scan_jobs", column)
        indexes = {index["name"] for index in inspector.get_indexes("scan_jobs")}
        if "ix_scan_jobs_manual_queue" in indexes:
            op.drop_index("ix_scan_jobs_manual_queue", table_name="scan_jobs")
        op.create_index(
            "ix_scan_jobs_manual_queue",
            "scan_jobs",
            ["trigger", "status", "next_attempt_at", "locked_until", "created_at"],
        )

    if "notification_deliveries" in tables:
        columns = {column["name"] for column in inspector.get_columns("notification_deliveries")}
        for name, column in (
            ("locked_until", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True)),
            ("lease_token", sa.Column("lease_token", sa.String(length=64), nullable=True)),
        ):
            if name not in columns:
                op.add_column("notification_deliveries", column)
        indexes = {index["name"] for index in inspector.get_indexes("notification_deliveries")}
        if "ix_notification_delivery_queue" in indexes:
            op.drop_index("ix_notification_delivery_queue", table_name="notification_deliveries")
        op.create_index(
            "ix_notification_delivery_queue",
            "notification_deliveries",
            ["status", "next_attempt_at", "locked_until"],
        )

    if "cloud_execution_leases" not in tables:
        op.create_table(
            "cloud_execution_leases",
            sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
            sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
            sa.Column("lease_token", sa.String(length=64), nullable=True),
            sa.Column("agent_cursor", sa.String(length=36), nullable=True),
            sa.Column("last_retention_cleanup_at", sa.DateTime(timezone=True), nullable=True),
            sa.PrimaryKeyConstraint("id"),
        )
    if bind.scalar(sa.text("SELECT 1 FROM cloud_execution_leases WHERE id = 1")) is None:
        op.execute(sa.text("INSERT INTO cloud_execution_leases (id) VALUES (1)"))

    if "cloud_cron_nonces" not in tables:
        op.create_table(
            "cloud_cron_nonces",
            sa.Column("nonce", sa.String(length=64), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
            sa.PrimaryKeyConstraint("nonce"),
        )
    nonce_indexes = {index["name"] for index in sa.inspect(bind).get_indexes("cloud_cron_nonces")}
    if "ix_cloud_cron_nonces_created_at" not in nonce_indexes:
        op.create_index("ix_cloud_cron_nonces_created_at", "cloud_cron_nonces", ["created_at"])


def _upgrade_without_inspection() -> None:
    op.add_column("scan_jobs", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("scan_jobs", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("scan_jobs", sa.Column("lease_token", sa.String(length=64), nullable=True))
    op.add_column("scan_jobs", sa.Column("attempt_count", sa.Integer(), server_default="0", nullable=False))
    op.create_index("ix_scan_jobs_manual_queue", "scan_jobs", ["trigger", "status", "next_attempt_at", "locked_until", "created_at"])
    op.add_column("notification_deliveries", sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True))
    op.add_column("notification_deliveries", sa.Column("lease_token", sa.String(length=64), nullable=True))
    op.drop_index("ix_notification_delivery_queue", table_name="notification_deliveries")
    op.create_index("ix_notification_delivery_queue", "notification_deliveries", ["status", "next_attempt_at", "locked_until"])
    op.create_table(
        "cloud_execution_leases",
        sa.Column("id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("lease_token", sa.String(length=64), nullable=True),
        sa.Column("agent_cursor", sa.String(length=36), nullable=True),
        sa.Column("last_retention_cleanup_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.execute(sa.text("INSERT INTO cloud_execution_leases (id) VALUES (1)"))
    op.create_table(
        "cloud_cron_nonces",
        sa.Column("nonce", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("nonce"),
    )
    op.create_index("ix_cloud_cron_nonces_created_at", "cloud_cron_nonces", ["created_at"])


def downgrade() -> None:
    op.drop_index("ix_cloud_cron_nonces_created_at", table_name="cloud_cron_nonces")
    op.drop_table("cloud_cron_nonces")
    op.drop_table("cloud_execution_leases")
    op.drop_index("ix_notification_delivery_queue", table_name="notification_deliveries")
    op.create_index(
        "ix_notification_delivery_queue",
        "notification_deliveries",
        ["status", "next_attempt_at"],
    )
    op.drop_column("notification_deliveries", "lease_token")
    op.drop_column("notification_deliveries", "locked_until")
    op.drop_index("ix_scan_jobs_manual_queue", table_name="scan_jobs")
    op.drop_column("scan_jobs", "attempt_count")
    op.drop_column("scan_jobs", "lease_token")
    op.drop_column("scan_jobs", "locked_until")
    op.drop_column("scan_jobs", "next_attempt_at")
