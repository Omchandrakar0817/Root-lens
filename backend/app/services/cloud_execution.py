from __future__ import annotations

import hashlib
import hmac
import re
import time
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, or_, select, text, update
from sqlalchemy.engine import Connection
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import engine
from app.models import CloudCronNonce, CloudExecutionLease, ScanJob
from app.services.scheduling import claim_due_schedules, execute_claimed

_NONCE_PATTERN = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
_LEASE_ROW_ID = 1
_CLOUD_ADVISORY_LOCK_KEY = 0x524F4F544C454E53


def verify_cloud_signature(
    secret: str,
    timestamp: str,
    nonce: str,
    signature: str,
    request_path: str,
    *,
    now: datetime | None = None,
) -> bool:
    if not secret or not _NONCE_PATTERN.fullmatch(nonce):
        return False
    if not re.fullmatch(r"[0-9]{10}", timestamp) or not re.fullmatch(r"[0-9a-f]{64}", signature):
        return False
    current_time = int((now or datetime.now(UTC)).timestamp())
    if abs(current_time - int(timestamp)) > get_settings().cloud_cron_timestamp_tolerance_seconds:
        return False
    message = f"{timestamp}\n{nonce}\nPOST\n{request_path}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature)


def try_acquire_cloud_advisory_lock() -> tuple[Connection | None, bool]:
    if engine.dialect.name != "postgresql":
        return None, True
    connection = engine.connect()
    try:
        acquired = connection.scalar(
            text("SELECT pg_try_advisory_xact_lock(:lock_key)"),
            {"lock_key": _CLOUD_ADVISORY_LOCK_KEY},
        )
        if not acquired:
            connection.rollback()
            connection.close()
            return None, False
        return connection, True
    except Exception:
        connection.close()
        raise


def release_cloud_advisory_lock(connection: Connection | None) -> None:
    if connection is None:
        return
    try:
        connection.rollback()
    finally:
        connection.close()


def consume_cloud_nonce(db: Session, nonce: str, *, now: datetime | None = None) -> bool:
    db.add(CloudCronNonce(nonce=nonce, created_at=now or datetime.now(UTC)))
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        return False
    return True


def acquire_cloud_lease(db: Session, *, now: datetime | None = None) -> str | None:
    current_time = now or datetime.now(UTC)
    if db.get(CloudExecutionLease, _LEASE_ROW_ID) is None:
        db.add(CloudExecutionLease(id=_LEASE_ROW_ID))
        try:
            db.commit()
        except IntegrityError:
            db.rollback()
    token = uuid.uuid4().hex
    result = db.execute(
        update(CloudExecutionLease)
        .where(
            CloudExecutionLease.id == _LEASE_ROW_ID,
            or_(CloudExecutionLease.locked_until.is_(None), CloudExecutionLease.locked_until <= current_time),
        )
        .values(
            lease_token=token,
            locked_until=current_time + timedelta(seconds=get_settings().cloud_execution_lease_seconds),
        )
    )
    if result.rowcount != 1:
        db.rollback()
        return None
    db.commit()
    return token


def cloud_lease_is_active(db: Session, token: str, *, now: datetime | None = None) -> bool:
    lease = db.get(CloudExecutionLease, _LEASE_ROW_ID)
    current_time = now or datetime.now(UTC)
    locked_until = lease.locked_until if lease else None
    if locked_until is not None and locked_until.tzinfo is None:
        locked_until = locked_until.replace(tzinfo=UTC)
    return bool(lease and lease.lease_token == token and locked_until and locked_until > current_time)


def release_cloud_lease(db: Session, token: str) -> None:
    db.execute(
        update(CloudExecutionLease)
        .where(CloudExecutionLease.id == _LEASE_ROW_ID, CloudExecutionLease.lease_token == token)
        .values(lease_token=None, locked_until=None)
    )
    db.commit()


def _delete_expired_nonces(db: Session, now: datetime) -> None:
    cutoff = now - timedelta(hours=get_settings().cloud_nonce_retention_hours)
    old_nonces = select(CloudCronNonce.nonce).where(CloudCronNonce.created_at < cutoff).limit(500)
    db.execute(delete(CloudCronNonce).where(CloudCronNonce.nonce.in_(old_nonces)))
    db.commit()


def _recover_stale_scheduled_scans(db: Session, now: datetime, limit: int) -> int:
    cutoff = now - timedelta(seconds=get_settings().cloud_execution_lease_seconds)
    stale_ids = (
        select(ScanJob.id)
        .where(
            ScanJob.trigger == "scheduled",
            ScanJob.status == "running",
            ScanJob.started_at <= cutoff,
        )
        .order_by(ScanJob.started_at.asc())
        .limit(limit)
    )
    result = db.execute(
        update(ScanJob)
        .where(ScanJob.id.in_(stale_ids))
        .values(
            status="failed",
            finished_at=now,
            error_message="Cloud scheduled scan lease expired",
        )
    )
    db.commit()
    return result.rowcount or 0


def run_cloud_execution(db: Session, lease_token: str) -> dict[str, object]:
    from app.services.manual_scans import process_manual_scans
    from app.services.notification_queue import process_notification_queue

    settings = get_settings()
    deadline = time.monotonic() + settings.cloud_execution_max_seconds
    outcome: dict[str, object] = {
        "scheduled": 0,
        "stale_scheduled_failed": 0,
        "manual": {"claimed": 0, "succeeded": 0, "retried": 0, "failed": 0},
        "agents": {"opened": 0, "recovered": 0},
        "notifications": {"processed": 0, "delivered": 0, "failed": 0},
        "retention_deleted": 0,
    }

    if cloud_lease_is_active(db, lease_token):
        outcome["stale_scheduled_failed"] = _recover_stale_scheduled_scans(
            db,
            datetime.now(UTC),
            settings.cloud_schedule_batch_size,
        )

    scheduled = 0
    while scheduled < settings.cloud_schedule_batch_size and time.monotonic() < deadline:
        if not cloud_lease_is_active(db, lease_token):
            break
        claims = claim_due_schedules(
            db,
            worker_id=f"cloud:{lease_token[:12]}",
            limit=1,
            lease_seconds=settings.cloud_execution_lease_seconds,
        )
        if not claims:
            break
        claimed = claims[0]
        if claimed.lease_token:
            execute_claimed(db, claimed.id, claimed.lease_token)
            scheduled += 1
    outcome["scheduled"] = scheduled

    manual = outcome["manual"]
    while manual["claimed"] < settings.cloud_manual_scan_batch_size and time.monotonic() < deadline:
        if not cloud_lease_is_active(db, lease_token):
            break
        result = process_manual_scans(
            db,
            limit=1,
            lease_seconds=settings.cloud_execution_lease_seconds,
            max_attempts=settings.cloud_manual_scan_max_attempts,
        )
        for key in manual:
            manual[key] += result[key]
        if not result["claimed"]:
            break

    if time.monotonic() < deadline and cloud_lease_is_active(db, lease_token):
        from app.workers.tasks import detect_agent_offline

        state = db.get(CloudExecutionLease, _LEASE_ROW_ID)
        agents = detect_agent_offline.run(
            cloud_run_token=lease_token,
            limit=settings.cloud_agent_batch_size,
            after_id=state.agent_cursor if state else None,
        )
        outcome["agents"] = agents
        state = db.get(CloudExecutionLease, _LEASE_ROW_ID)
        if state is not None:
            state.agent_cursor = agents.get("next_cursor")
            db.commit()

    notifications = outcome["notifications"]
    while notifications["processed"] < settings.cloud_notification_batch_size and time.monotonic() < deadline:
        if not cloud_lease_is_active(db, lease_token):
            break
        result = process_notification_queue(
            db,
            limit=1,
            lease_seconds=settings.notification_lease_seconds,
        )
        for key in notifications:
            notifications[key] += result[key]
        if not result["processed"]:
            break

    now = datetime.now(UTC)
    state = db.get(CloudExecutionLease, _LEASE_ROW_ID)
    cleanup_due = bool(
        state
        and now.hour >= 3
        and (state.last_retention_cleanup_at is None or state.last_retention_cleanup_at.date() < now.date())
    )
    if cleanup_due and time.monotonic() < deadline and cloud_lease_is_active(db, lease_token):
        from app.workers.tasks import purge_old_agent_metrics

        result = purge_old_agent_metrics.run(
            cloud_run_token=lease_token,
            limit=settings.cloud_retention_batch_size,
        )
        deleted = result["deleted"]
        outcome["retention_deleted"] = deleted
        state = db.get(CloudExecutionLease, _LEASE_ROW_ID)
        if state is not None and deleted < settings.cloud_retention_batch_size:
            state.last_retention_cleanup_at = now
            db.commit()

    _delete_expired_nonces(db, datetime.now(UTC))
    return outcome
