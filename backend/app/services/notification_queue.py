from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import NotificationDelivery, User
from app.services.notifications import prepare_legacy_notification, send_notification

logger = logging.getLogger(__name__)


def process_notification_queue(
    db: Session,
    *,
    limit: int = 50,
    lease_seconds: int = 180,
    now: datetime | None = None,
) -> dict[str, int]:
    settings = get_settings()
    claimed_at = now or datetime.now(UTC)
    exhausted_ids = (
        select(NotificationDelivery.id)
        .where(
            NotificationDelivery.status == "sending",
            NotificationDelivery.locked_until <= claimed_at,
            NotificationDelivery.attempt_count >= settings.notification_max_attempts,
        )
        .limit(limit)
    )
    db.execute(
        update(NotificationDelivery)
        .where(NotificationDelivery.id.in_(exhausted_ids))
        .values(
            status="failed",
            error="Delivery lease expired after maximum attempts",
            locked_until=None,
            lease_token=None,
        )
    )
    ready = and_(
        NotificationDelivery.status.in_(["pending", "retry"]),
        or_(NotificationDelivery.next_attempt_at.is_(None), NotificationDelivery.next_attempt_at <= claimed_at),
        NotificationDelivery.attempt_count < settings.notification_max_attempts,
    )
    expired = and_(
        NotificationDelivery.status == "sending",
        NotificationDelivery.locked_until <= claimed_at,
        NotificationDelivery.attempt_count < settings.notification_max_attempts,
    )
    rows = db.scalars(
        select(NotificationDelivery)
        .where(or_(ready, expired))
        .order_by(NotificationDelivery.created_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    claims: list[tuple[uuid.UUID, str]] = []
    for row in rows:
        token = uuid.uuid4().hex
        row.status = "sending"
        row.attempt_count += 1
        row.last_attempt_at = claimed_at
        row.locked_until = claimed_at + timedelta(seconds=lease_seconds)
        row.lease_token = token
        claims.append((row.id, token))
    db.commit()

    delivered = 0
    failed = 0
    for delivery_id, token in claims:
        row = db.get(NotificationDelivery, delivery_id)
        if row is None or row.lease_token != token:
            continue
        user = db.get(User, row.user_id)
        if user is None or not user.notify_email:
            row.status = "cancelled"
            row.locked_until = None
            row.lease_token = None
            db.commit()
            continue
        try:
            prepare_legacy_notification(db, row, user)
            send_notification(user.email, row.subject, row.body, row.html_body)
        except Exception as exc:
            logger.exception("Notification delivery %s failed", delivery_id)
            db.rollback()
            row = db.get(NotificationDelivery, delivery_id)
            if row is None or row.lease_token != token:
                continue
            row.error = str(exc)[:2000]
            row.locked_until = None
            row.lease_token = None
            if row.attempt_count >= settings.notification_max_attempts:
                row.status = "failed"
            else:
                row.status = "retry"
                delay = 60 * (2 ** (row.attempt_count - 1))
                row.next_attempt_at = datetime.now(UTC) + timedelta(seconds=delay)
            db.commit()
            failed += 1
            continue

        row.status = "delivered"
        row.delivered_at = datetime.now(UTC)
        row.error = None
        row.locked_until = None
        row.lease_token = None
        db.commit()
        delivered += 1

    return {"processed": len(claims), "delivered": delivered, "failed": failed}
