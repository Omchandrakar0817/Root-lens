from __future__ import annotations

import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import and_, or_, select, update
from sqlalchemy.orm import Session

from app.models import ScanJob, Website
from app.services.monitoring import run_scan

logger = logging.getLogger(__name__)


def queue_manual_scan(db: Session, website: Website) -> ScanJob:
    db.execute(select(Website.id).where(Website.id == website.id).with_for_update())
    existing = db.scalars(
        select(ScanJob)
        .where(
            ScanJob.website_id == website.id,
            ScanJob.trigger == "manual",
            ScanJob.status.in_(["queued", "running"]),
        )
        .order_by(ScanJob.created_at.asc())
        .limit(1)
    ).first()
    if existing is not None:
        return existing
    job = ScanJob(
        website_id=website.id,
        user_id=website.user_id,
        trigger="manual",
        status="queued",
        is_simulated=False,
        next_attempt_at=datetime.now(UTC),
    )
    db.add(job)
    db.commit()
    db.refresh(job)
    return job


def process_manual_scans(
    db: Session,
    *,
    limit: int,
    lease_seconds: int,
    max_attempts: int,
) -> dict[str, int]:
    now = datetime.now(UTC)
    exhausted_ids = (
        select(ScanJob.id)
        .where(
            ScanJob.trigger == "manual",
            ScanJob.status == "running",
            ScanJob.locked_until <= now,
            ScanJob.attempt_count >= max_attempts,
        )
        .limit(limit)
    )
    db.execute(
        update(ScanJob)
        .where(ScanJob.id.in_(exhausted_ids))
        .values(
            status="failed",
            finished_at=now,
            error_message="Manual scan lease expired after maximum attempts",
            locked_until=None,
            lease_token=None,
        )
    )
    eligible = or_(
        and_(
            ScanJob.status == "queued",
            or_(ScanJob.next_attempt_at.is_(None), ScanJob.next_attempt_at <= now),
        ),
        and_(ScanJob.status == "running", ScanJob.locked_until <= now),
    )
    rows = db.scalars(
        select(ScanJob)
        .where(
            ScanJob.trigger == "manual",
            ScanJob.is_simulated.is_(False),
            eligible,
            ScanJob.attempt_count < max_attempts,
        )
        .order_by(ScanJob.created_at.asc())
        .limit(limit)
        .with_for_update(skip_locked=True)
    ).all()
    claims: list[tuple[uuid.UUID, str]] = []
    for row in rows:
        token = uuid.uuid4().hex
        row.status = "running"
        row.started_at = now
        row.finished_at = None
        row.locked_until = now + timedelta(seconds=lease_seconds)
        row.lease_token = token
        row.attempt_count += 1
        claims.append((row.id, token))
    db.commit()

    succeeded = 0
    retried = 0
    failed = 0
    for job_id, token in claims:
        job = db.get(ScanJob, job_id)
        website = db.get(Website, job.website_id) if job else None
        if job is None or website is None or website.is_simulated:
            if job is not None and job.lease_token == token:
                job.status = "failed"
                job.finished_at = datetime.now(UTC)
                job.error_message = "Manual scan website is unavailable"
                job.locked_until = None
                job.lease_token = None
                db.commit()
            failed += 1
            continue
        try:
            run_scan(db, website, trigger="manual", job=job)
        except Exception as exc:
            logger.exception("Manual scan %s failed", job_id)
            db.rollback()
            job = db.get(ScanJob, job_id)
            if job is not None and job.lease_token == token:
                if job.attempt_count < max_attempts:
                    job.status = "queued"
                    job.next_attempt_at = datetime.now(UTC) + timedelta(
                        seconds=60 * (2 ** (job.attempt_count - 1))
                    )
                    job.finished_at = None
                    retried += 1
                else:
                    job.status = "failed"
                    job.finished_at = datetime.now(UTC)
                    failed += 1
                job.error_message = exc.__class__.__name__
                job.locked_until = None
                job.lease_token = None
                db.commit()
            continue

        job = db.get(ScanJob, job_id)
        if job is not None and job.lease_token == token:
            job.locked_until = None
            job.lease_token = None
            job.next_attempt_at = None
            db.commit()
        succeeded += 1

    return {"claimed": len(claims), "succeeded": succeeded, "retried": retried, "failed": failed}
