import logging
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import delete, select

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models import AgentMetric, Incident, IncidentEvent, MonitoringAgent, ScanJob, User, Website
from app.services.scheduling import claim_due_schedules, execute_claimed
from app.services.cloud_execution import cloud_lease_is_active
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def _task_execution_allowed(db, cloud_run_token: str | None = None) -> bool:
    settings = get_settings()
    if settings.scheduled_execution_mode == "celery":
        return cloud_run_token is None
    return bool(cloud_run_token and cloud_lease_is_active(db, cloud_run_token))


@celery_app.task(name="app.workers.tasks.dispatch_due_monitors")
def dispatch_due_monitors() -> dict:
    if get_settings().scheduled_execution_mode != "celery":
        return {"claimed": 0, "disabled": True}
    db = SessionLocal()
    try:
        claimed = claim_due_schedules(db, worker_id=dispatch_due_monitors.request.id or "beat", limit=2)
        ids = [(str(row.id), row.lease_token) for row in claimed if row.lease_token]
    finally:
        db.close()
    for schedule_id, token in ids:
        run_scheduled_scan.delay(schedule_id, token)
    return {"claimed": len(ids)}


@celery_app.task(name="app.workers.tasks.run_scheduled_scan", bind=True, max_retries=0)
def run_scheduled_scan(self, schedule_id: str, lease_token: str) -> str:
    if get_settings().scheduled_execution_mode != "celery":
        return "disabled"
    db = SessionLocal()
    try:
        return execute_claimed(db, uuid.UUID(schedule_id), lease_token)
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.run_manual_scan")
def run_manual_scan(website_id: str) -> str:
    from app.services.monitoring import run_scan
    from app.services.manual_scans import queue_manual_scan

    db = SessionLocal()
    try:
        try:
            parsed_id = uuid.UUID(str(website_id))
        except (TypeError, ValueError, AttributeError):
            return "invalid"
        website = db.get(Website, parsed_id)
        if website is None or website.is_simulated:
            return "missing"
        if get_settings().scheduled_execution_mode == "cloud":
            return str(queue_manual_scan(db, website).id)
        job = run_scan(db, website, trigger="manual")
        return str(job.id)
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.purge_old_agent_metrics")
def purge_old_agent_metrics(cloud_run_token: str | None = None, limit: int | None = None) -> dict:
    settings = get_settings()
    db = SessionLocal()
    try:
        if not _task_execution_allowed(db, cloud_run_token):
            return {"deleted": 0, "disabled": True}
        cutoff = datetime.now(UTC) - timedelta(days=settings.agent_metric_retention_days)
        statement = delete(AgentMetric).where(AgentMetric.recorded_at < cutoff)
        if limit is not None:
            eligible = (
                select(AgentMetric.id)
                .where(AgentMetric.recorded_at < cutoff)
                .order_by(AgentMetric.recorded_at.asc())
                .limit(limit)
            )
            statement = delete(AgentMetric).where(AgentMetric.id.in_(eligible))
        result = db.execute(statement)
        db.commit()
        return {"deleted": result.rowcount or 0}
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.process_notification_queue", max_retries=0)
def process_notification_queue(cloud_run_token: str | None = None, limit: int = 50) -> dict:
    from app.services.notification_queue import process_notification_queue as process

    settings = get_settings()
    db = SessionLocal()
    try:
        if not _task_execution_allowed(db, cloud_run_token):
            return {"processed": 0, "delivered": 0, "failed": 0, "disabled": True}
        return process(db, limit=limit, lease_seconds=settings.notification_lease_seconds)
    finally:
        db.close()


@celery_app.task(name="app.workers.tasks.detect_agent_offline")
def detect_agent_offline(
    cloud_run_token: str | None = None,
    limit: int | None = None,
    after_id: str | None = None,
) -> dict:
    db = SessionLocal()
    opened = 0
    recovered = 0
    try:
        if not _task_execution_allowed(db, cloud_run_token):
            return {"opened": 0, "recovered": 0, "disabled": True}
        now = datetime.now(UTC)
        statement = select(MonitoringAgent).where(MonitoringAgent.revoked_at.is_(None)).order_by(MonitoringAgent.id)
        if after_id:
            statement = statement.where(MonitoringAgent.id > uuid.UUID(after_id))
        if limit is not None:
            statement = statement.limit(limit)
        agents = db.scalars(statement).all()
        for agent in agents:
            website = db.get(Website, agent.website_id) if agent.website_id else None
            if agent.website_id and (website is None or website.is_simulated):
                continue
            fingerprint = f"agent-offline:{agent.id}"
            offline_threshold = 300
            if agent.last_seen_at is not None:
                last_seen = agent.last_seen_at
                if last_seen.tzinfo is None:
                    last_seen = last_seen.replace(tzinfo=UTC)
                offline = (now - last_seen).total_seconds() > 300
            else:
                offline_threshold = 600
                offline = agent.created_at is not None and (now - agent.created_at).total_seconds() > offline_threshold
            if offline:
                if website:
                    existing = db.scalars(
                        select(Incident).where(
                            Incident.website_id == website.id,
                            Incident.fingerprint == fingerprint,
                            Incident.status.in_(["open", "acknowledged"]),
                        )
                    ).first()
                    if existing:
                        if agent.offline_since is None:
                            agent.offline_since = existing.detected_at
                        continue
                if agent.offline_since is None:
                    agent.offline_since = now
                if website is None:
                    user = db.get(User, agent.user_id)
                    if user:
                        from app.services.notifications import queue_notification

                        delivery = queue_notification(
                            db,
                            user=user,
                            event_key=f"agent-offline:{agent.id}:opened:{agent.offline_since.isoformat()}",
                            event_type="agent_disconnection",
                            subject=f"RootLens: monitoring agent offline - {agent.name}",
                            body=f"Standalone monitoring agent '{agent.name}' has stopped sending telemetry.",
                            agent_id=agent.id,
                            occurred_at=agent.offline_since,
                            status_override="Open",
                            severity_override="high",
                            category_override="agent_offline",
                            extra_evidence={
                                "last_seen_at": agent.last_seen_at.isoformat() if agent.last_seen_at else None,
                                "offline_threshold_seconds": offline_threshold,
                            },
                        )
                        if delivery:
                            opened += 1
                    continue
                last_metric = db.scalars(
                    select(AgentMetric)
                    .where(AgentMetric.agent_id == agent.id)
                    .order_by(AgentMetric.recorded_at.desc())
                    .limit(1)
                ).first()
                incident_evidence = {
                    "agent_id": str(agent.id),
                    "last_seen_at": agent.last_seen_at.isoformat() if agent.last_seen_at else None,
                    "offline_threshold_seconds": offline_threshold,
                }
                if last_metric:
                    incident_evidence["before_metrics"] = {
                        "cpu_percent": last_metric.cpu_percent,
                        "memory_percent": last_metric.memory_percent,
                        "disk_percent": last_metric.disk_percent,
                    }
                job = ScanJob(
                    website_id=website.id,
                    user_id=website.user_id,
                    trigger="agent-offline",
                    status="succeeded",
                    started_at=now,
                    finished_at=now,
                )
                db.add(job)
                db.flush()
                incident = Incident(
                    website_id=website.id,
                    user_id=website.user_id,
                    public_id="INC-" + uuid.uuid4().hex[:8].upper(),
                    title=f"Monitoring agent {agent.name} is offline",
                    category="agent_offline",
                    severity="high",
                    status="open",
                    fingerprint=fingerprint,
                    detected_at=now,
                    symptoms=["The host agent stopped sending telemetry."],
                    evidence=incident_evidence,
                    is_simulated=False,
                    scan_job_id=job.id,
                )
                db.add(incident)
                db.flush()
                db.add(IncidentEvent(incident_id=incident.id, event_type="opened", message="Agent heartbeat exceeded the offline threshold.", actor="detector"))
                from app.services.notifications import queue_notification
                user = db.get(User, website.user_id)
                if user:
                    queue_notification(
                        db,
                        user=user,
                        event_key=f"incident:{incident.id}:opened",
                        event_type="agent_disconnection",
                        subject=f"RootLens: monitoring agent offline - {agent.name}",
                        body=(
                            f"The monitoring agent '{agent.name}' for {website.name} has missed its "
                            f"{offline_threshold // 60}-minute heartbeat threshold."
                        ),
                        incident_id=incident.id,
                        agent_id=agent.id,
                        website_id=website.id,
                    )
                opened += 1
            else:
                if website is None:
                    if agent.offline_since is None:
                        continue
                    offline_since = agent.offline_since
                    if offline_since.tzinfo is None:
                        offline_since = offline_since.replace(tzinfo=UTC)
                    user = db.get(User, agent.user_id)
                    if user:
                        from app.services.notifications import queue_notification

                        queue_notification(
                            db,
                            user=user,
                            event_key=f"agent-offline:{agent.id}:recovered:{offline_since.isoformat()}",
                            event_type="recovery",
                            subject=f"RootLens: monitoring agent recovered - {agent.name}",
                            body=f"Standalone monitoring agent '{agent.name}' is receiving telemetry again.",
                            agent_id=agent.id,
                            occurred_at=now,
                            status_override="Resolved",
                            severity_override="high",
                            category_override="agent_offline",
                            extra_evidence={
                                "recovery_duration_seconds": (now - offline_since).total_seconds(),
                            },
                        )
                    agent.offline_since = None
                    recovered += 1
                    continue
                open_rows = db.scalars(
                    select(Incident).where(
                        Incident.website_id == website.id,
                        Incident.category == "agent_offline",
                        Incident.fingerprint == fingerprint,
                        Incident.status.in_(["open", "acknowledged"]),
                    )
                ).all()
                for incident in open_rows:
                    incident.status = "resolved"
                    incident.resolved_at = now
                    latest_metric = db.scalars(
                        select(AgentMetric)
                        .where(AgentMetric.agent_id == agent.id)
                        .order_by(AgentMetric.recorded_at.desc())
                        .limit(1)
                    ).first()
                    if latest_metric:
                        incident.evidence = {
                            **incident.evidence,
                            "recovery_metrics": {
                                "cpu_percent": latest_metric.cpu_percent,
                                "memory_percent": latest_metric.memory_percent,
                                "disk_percent": latest_metric.disk_percent,
                            },
                            "recovery_observed_at": latest_metric.recorded_at.isoformat(),
                        }
                    db.add(IncidentEvent(incident_id=incident.id, event_type="resolved", message="The monitoring agent resumed heartbeat telemetry.", actor="detector"))
                    user = db.get(User, website.user_id)
                    if user:
                        from app.services.notifications import queue_notification
                        queue_notification(
                            db,
                            user=user,
                            event_key=f"incident:{incident.id}:recovered",
                            event_type="recovery",
                            subject=f"RootLens: monitoring agent recovered - {agent.name}",
                            body=f"The monitoring agent '{agent.name}' for {website.name} is receiving telemetry again.",
                            incident_id=incident.id,
                            agent_id=agent.id,
                            website_id=website.id,
                        )
                    recovered += 1
                agent.offline_since = None
        db.commit()
        return {
            "opened": opened,
            "recovered": recovered,
            "next_cursor": str(agents[-1].id) if limit is not None and len(agents) == limit else None,
        }
    finally:
        db.close()


def enqueue_scan(website_id: str) -> bool:
    if get_settings().scheduled_execution_mode == "cloud":
        return False
    try:
        import redis

        probe = redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=2)
        probe.ping()
        run_manual_scan.delay(website_id)
        return True
    except Exception:
        logger.warning("Could not enqueue manual scan for website %s; falling back to inline execution", website_id, exc_info=True)
        return False
