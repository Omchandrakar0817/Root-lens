import uuid
from datetime import UTC, datetime, timedelta
from math import ceil
from pathlib import Path

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from fastapi.responses import FileResponse, Response
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.security import hash_token, new_token
from app.models import (
    AgentMetric,
    AiRecommendation,
    Anomaly,
    AvailabilityMeasurement,
    Incident,
    IncidentEvent,
    MonitoringAgent,
    PerformanceResult,
    Report,
    RcaAnalysis,
    ScanJob,
    SecurityResult,
    SeoResult,
    User,
    Website,
)
from app.schemas.common import AgentCreate, AgentMetricIn, ReportRequest
from app.services.report_exports import render_report_csv, render_report_pdf, report_filename

router = APIRouter(tags=["platform"])


@router.get("/dashboard")
def dashboard(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    site_stmt = select(Website).where(Website.is_simulated.is_(False))
    if user.role != "admin":
        site_stmt = site_stmt.where(Website.user_id == user.id)
    sites = db.scalars(site_stmt).all()
    incident_stmt = select(Incident).where(Incident.status.in_(["open", "acknowledged"]), Incident.is_simulated.is_(False))
    if user.role != "admin":
        incident_stmt = incident_stmt.where(Incident.user_id == user.id)
    incidents = db.scalars(incident_stmt.order_by(Incident.detected_at.desc()).limit(8)).all()
    healthy = sum(1 for site in sites if site.latest_status == "healthy")
    issues = sum(1 for site in sites if site.latest_status in {"degraded", "down"})
    uptime_values = []
    series = []
    for site in sites:
        rows = db.scalars(
            select(AvailabilityMeasurement)
            .where(AvailabilityMeasurement.website_id == site.id, AvailabilityMeasurement.is_simulated.is_(False))
            .order_by(AvailabilityMeasurement.checked_at.desc())
            .limit(48)
        ).all()
        if rows:
            uptime_values.append(100 * sum(1 for row in rows if row.is_up) / len(rows))
            valid_points = [
                {"checked_at": row.checked_at, "response_time_ms": row.response_time_ms, "is_up": row.is_up}
                for row in reversed(rows)
                if row.response_time_ms is not None
            ]
            if valid_points:
                series.append(
                    {
                        "website": site.name,
                        "website_id": str(site.id),
                        "latest_response_time_ms": valid_points[-1]["response_time_ms"],
                        "points": valid_points,
                    }
                )
    return {
        "total_websites": len(sites),
        "healthy_websites": healthy,
        "websites_with_issues": issues,
        "unknown_websites": len(sites) - healthy - issues,
        "websites": [
            {
                "id": str(site.id),
                "name": site.name,
                "url": site.url,
                "latest_status": site.latest_status,
                "latest_checked_at": site.latest_checked_at,
            }
            for site in sites
        ],
        "active_incidents": len(incidents),
        "uptime_percent": round(sum(uptime_values) / len(uptime_values), 2) if uptime_values else None,
        "recent_incidents": [
            {
                "id": str(item.id),
                "public_id": item.public_id,
                "title": item.title,
                "severity": item.severity,
                "status": item.status,
                "is_simulated": item.is_simulated,
                "detected_at": item.detected_at,
            }
            for item in incidents
        ],
        "response_series": series,
        "message": None if sites else "Add a website to start monitoring. Charts stay empty until real scans exist.",
    }


@router.get("/insights")
def insights(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    stmt = select(AiRecommendation).order_by(AiRecommendation.created_at.desc()).limit(30)
    if user.role != "admin":
        stmt = stmt.where(AiRecommendation.user_id == user.id)
    rows = db.scalars(stmt).all()
    return [
        {
            "id": str(row.id),
            "source": row.source,
            "kind": row.kind,
            "content": row.content,
            "is_simulated": row.is_simulated,
            "created_at": row.created_at,
            "incident_id": str(row.incident_id) if row.incident_id else None,
            "website_id": str(row.website_id) if row.website_id else None,
        }
        for row in rows
    ]


@router.get("/analytics")
def analytics(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    site_stmt = select(Website).where(Website.is_simulated.is_(False))
    if user.role != "admin":
        site_stmt = site_stmt.where(Website.user_id == user.id)
    site_ids = [site.id for site in db.scalars(site_stmt).all()]
    if not site_ids:
        return {"anomalies": [], "forecasts": [], "message": "No measurements yet. Anomaly detection starts after scans are stored."}
    rows = db.scalars(
        select(Anomaly)
        .where(Anomaly.website_id.in_(site_ids), Anomaly.is_simulated.is_(False))
        .order_by(Anomaly.detected_at.desc())
        .limit(100)
    ).all()
    return {
        "anomalies": [_anomaly(row) for row in rows if row.record_type == "anomaly"],
        "forecasts": [_anomaly(row) for row in rows if row.record_type == "forecast"],
        "message": "Forecasts appear only after at least 20 real samples per metric. Isolation Forest is marked trained only after the configured sample threshold. CPU, RAM, disk, and response-time metrics remain isolated by website.",
    }


def _anomaly(row: Anomaly) -> dict:
    return {
        "id": str(row.id),
        "website_id": str(row.website_id),
        "metric": row.metric,
        "method": row.method,
        "model_trained": row.model_trained,
        "score": row.score,
        "is_anomaly": row.is_anomaly,
        "value": row.value,
        "baseline": row.baseline,
        "evidence": row.evidence,
        "is_simulated": row.is_simulated,
        "detected_at": row.detected_at,
    }


@router.post("/reports")
def create_report(body: ReportRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    sites_stmt = select(Website).where(Website.is_simulated.is_(False))
    if body.website_id:
        sites_stmt = sites_stmt.where(Website.id == body.website_id)
    if user.role != "admin":
        sites_stmt = sites_stmt.where(Website.user_id == user.id)
    sites = db.scalars(sites_stmt).all()
    if body.website_id and not sites:
        raise HTTPException(status_code=404, detail="Website not found")
    sections = []
    period_dates = []
    for site in sites:
        points = db.scalars(
            select(AvailabilityMeasurement)
            .where(AvailabilityMeasurement.website_id == site.id, AvailabilityMeasurement.is_simulated.is_(False))
            .order_by(AvailabilityMeasurement.checked_at.desc())
            .limit(100)
        ).all()
        incidents = db.scalars(
            select(Incident)
            .where(Incident.website_id == site.id, Incident.is_simulated.is_(False))
            .order_by(Incident.detected_at.desc())
            .limit(10)
        ).all()
        scans = db.scalars(
            select(ScanJob)
            .where(ScanJob.website_id == site.id, ScanJob.is_simulated.is_(False))
            .order_by(ScanJob.created_at.desc())
            .limit(20)
        ).all()
        performance_results = db.scalars(
            select(PerformanceResult)
            .where(PerformanceResult.website_id == site.id, PerformanceResult.is_simulated.is_(False))
            .order_by(PerformanceResult.fetched_at.desc())
            .limit(20)
        ).all()
        security_results = db.scalars(
            select(SecurityResult)
            .where(SecurityResult.website_id == site.id, SecurityResult.is_simulated.is_(False))
            .order_by(SecurityResult.checked_at.desc())
            .limit(20)
        ).all()
        seo_results = db.scalars(
            select(SeoResult)
            .where(SeoResult.website_id == site.id, SeoResult.is_simulated.is_(False))
            .order_by(SeoResult.checked_at.desc())
            .limit(20)
        ).all()
        uptime = round(100 * sum(1 for point in points if point.is_up) / len(points), 2) if points else None
        period_dates.extend(point.checked_at for point in points)
        period_dates.extend(item.detected_at for item in incidents)
        period_dates.extend(scan.created_at for scan in scans if scan.created_at)
        period_dates.extend(item.fetched_at for item in performance_results)
        period_dates.extend(item.checked_at for item in security_results)
        period_dates.extend(item.checked_at for item in seo_results)
        rca_results = []
        ai_results = []
        for incident in incidents:
            rca = db.scalars(select(RcaAnalysis).where(RcaAnalysis.incident_id == incident.id).order_by(RcaAnalysis.created_at.desc())).first()
            ai = db.scalars(
                select(AiRecommendation)
                .where(AiRecommendation.incident_id == incident.id, AiRecommendation.is_simulated.is_(False))
                .order_by(AiRecommendation.created_at.desc())
            ).first()
            if rca:
                rca_results.append(
                    {
                        "incident": incident.public_id,
                        "observed_problem": rca.observed_problem,
                        "hypotheses": rca.hypotheses,
                        "verification_steps": rca.verification_steps,
                        "recommended_actions": rca.recommended_actions,
                        "preventive_measures": rca.preventive_measures,
                    }
                )
            if ai:
                ai_results.append({"incident": incident.public_id, "source": ai.source, "content": ai.content, "created_at": ai.created_at.isoformat()})
        host_agents = db.scalars(
            select(MonitoringAgent).where(
                MonitoringAgent.user_id == site.user_id,
                MonitoringAgent.website_id == site.id,
                MonitoringAgent.revoked_at.is_(None),
            )
        ).all()
        agent_ids = [agent.id for agent in host_agents]
        host_metrics = db.scalars(
            select(AgentMetric)
            .where(AgentMetric.agent_id.in_(agent_ids))
            .order_by(AgentMetric.recorded_at.desc())
            .limit(100)
        ).all() if agent_ids else []
        period_dates.extend(metric.recorded_at for metric in host_metrics)
        resource_anomalies = db.scalars(
            select(Anomaly)
            .where(
                Anomaly.website_id == site.id,
                Anomaly.metric.in_(["cpu_percent", "memory_percent", "disk_percent"]),
                Anomaly.is_simulated.is_(False),
            )
            .order_by(Anomaly.detected_at.desc())
            .limit(30)
        ).all()
        ml_anomalies = db.scalars(
            select(Anomaly)
            .where(
                Anomaly.website_id == site.id,
                Anomaly.record_type != "forecast",
                Anomaly.is_simulated.is_(False),
            )
            .order_by(Anomaly.detected_at.desc())
            .limit(30)
        ).all()
        forecasts = db.scalars(
            select(Anomaly)
            .where(
                Anomaly.website_id == site.id,
                Anomaly.record_type == "forecast",
                Anomaly.is_simulated.is_(False),
            )
            .order_by(Anomaly.detected_at.desc())
            .limit(20)
        ).all()
        period_dates.extend(item.detected_at for item in resource_anomalies)
        period_dates.extend(item.detected_at for item in ml_anomalies)
        period_dates.extend(item.detected_at for item in forecasts)
        sections.append(
            {
                "kind": "website",
                "website": site.name,
                "url": site.url,
                "status": site.latest_status,
                "latest_checked_at": site.latest_checked_at.isoformat() if site.latest_checked_at else None,
                "samples": len(points),
                "uptime_percent": uptime,
                "incidents": [
                    {
                        "public_id": item.public_id,
                        "title": item.title,
                        "category": item.category,
                        "severity": item.severity,
                        "status": item.status,
                        "detected_at": item.detected_at.isoformat(),
                        "resolved_at": item.resolved_at.isoformat() if item.resolved_at else None,
                        "symptoms": item.symptoms,
                        "evidence": item.evidence,
                        "simulated": item.is_simulated,
                    }
                    for item in incidents
                ],
                "recent_scans": [{"status": scan.status, "trigger": scan.trigger, "created_at": scan.created_at.isoformat() if scan.created_at else None, "simulated": scan.is_simulated} for scan in scans],
                "availability_samples": [
                    {
                        "checked_at": point.checked_at.isoformat(),
                        "is_up": point.is_up,
                        "confirmed_failure": point.confirmed_failure,
                        "http_status": point.http_status,
                        "response_time_ms": point.response_time_ms,
                        "dns_ok": point.dns_ok,
                        "tls_valid": point.tls_valid,
                        "error_type": point.error_type,
                    }
                    for point in reversed(points)
                ],
                "security_checks": [
                    {
                        "checked_at": item.checked_at.isoformat(),
                        "https_available": item.https_available,
                        "redirects_to_https": item.redirects_to_https,
                        "cert_valid": item.cert_valid,
                        "cert_expires_at": item.cert_expires_at.isoformat() if item.cert_expires_at else None,
                        "days_until_expiry": item.days_until_expiry,
                        "cert_issuer": item.cert_issuer,
                        "headers": item.headers,
                        "findings": item.findings,
                    }
                    for item in security_results
                ],
                "pagespeed_results": [
                    {
                        "fetched_at": item.fetched_at.isoformat(),
                        "strategy": item.strategy,
                        "available": item.available,
                        "error_message": item.error_message,
                        "performance_score": item.performance_score,
                        "accessibility_score": item.accessibility_score,
                        "seo_score": item.seo_score,
                        "best_practices_score": item.best_practices_score,
                        "lcp_ms": item.lcp_ms,
                        "cls": item.cls,
                        "inp_ms": item.inp_ms,
                        "fcp_ms": item.fcp_ms,
                        "tbt_ms": item.tbt_ms,
                        "opportunities": item.opportunities,
                    }
                    for item in performance_results
                ],
                "seo_results": [
                    {
                        "checked_at": item.checked_at.isoformat(),
                        "title": item.title,
                        "meta_description": item.meta_description,
                        "h1_count": item.h1_count,
                        "canonical": item.canonical,
                        "robots_txt_present": item.robots_txt_present,
                        "sitemap_present": item.sitemap_present,
                        "images_checked": item.images_checked,
                        "images_missing_alt": item.images_missing_alt,
                        "forms_missing_labels": item.forms_missing_labels,
                        "broken_links": item.broken_links,
                        "findings": item.findings,
                    }
                    for item in seo_results
                ],
                "rca": rca_results,
                "ai_insights": ai_results,
                "host_telemetry": {
                    "sample_count": len(host_metrics),
                    "agents": [{"name": agent.name} for agent in host_agents],
                    "metrics": [
                        {
                            "agent_name": next((agent.name for agent in host_agents if agent.id == metric.agent_id), None),
                            "recorded_at": metric.recorded_at.isoformat(),
                            "cpu_percent": metric.cpu_percent,
                            "memory_percent": metric.memory_percent,
                            "disk_percent": metric.disk_percent,
                            "uptime_seconds": metric.uptime_seconds,
                        }
                        for metric in reversed(host_metrics)
                    ],
                    "latest": {
                        "cpu_percent": host_metrics[0].cpu_percent if host_metrics else None,
                        "memory_percent": host_metrics[0].memory_percent if host_metrics else None,
                        "disk_percent": host_metrics[0].disk_percent if host_metrics else None,
                        "uptime_seconds": host_metrics[0].uptime_seconds if host_metrics else None,
                        "recorded_at": host_metrics[0].recorded_at.isoformat() if host_metrics else None,
                    },
                    "resource_anomalies": [
                        {"metric": row.metric, "is_anomaly": row.is_anomaly, "value": row.value, "baseline": row.baseline, "detected_at": row.detected_at.isoformat()}
                        for row in resource_anomalies
                    ],
                    "forecasts": [
                        {"metric": row.metric, "value": row.value, "evidence": row.evidence, "detected_at": row.detected_at.isoformat()}
                        for row in forecasts
                    ],
                },
                "ml_anomalies": [
                    {
                        "metric": row.metric,
                        "record_type": row.record_type,
                        "method": row.method,
                        "model_trained": row.model_trained,
                        "score": row.score,
                        "is_anomaly": row.is_anomaly,
                        "value": row.value,
                        "baseline": row.baseline,
                        "evidence": row.evidence,
                        "detected_at": row.detected_at.isoformat(),
                    }
                    for row in ml_anomalies
                ],
                "forecasts": [
                    {"metric": row.metric, "value": row.value, "evidence": row.evidence, "detected_at": row.detected_at.isoformat()}
                    for row in forecasts
                ],
            }
        )
    if not body.website_id:
        agents_stmt = select(MonitoringAgent).where(
            MonitoringAgent.website_id.is_(None),
            MonitoringAgent.revoked_at.is_(None),
        )
        if user.role != "admin":
            agents_stmt = agents_stmt.where(MonitoringAgent.user_id == user.id)
        standalone_agents = db.scalars(agents_stmt).all()
        for agent in standalone_agents:
            host_metrics = db.scalars(
                select(AgentMetric)
                .where(AgentMetric.agent_id == agent.id)
                .order_by(AgentMetric.recorded_at.desc())
                .limit(100)
            ).all()
            period_dates.extend(metric.recorded_at for metric in host_metrics)
            latest = host_metrics[0] if host_metrics else None
            sections.append(
                {
                    "kind": "server",
                    "website": agent.name,
                    "url": None,
                    "status": "unknown",
                    "latest_checked_at": latest.recorded_at.isoformat() if latest else None,
                    "samples": 0,
                    "uptime_percent": None,
                    "incidents": [],
                    "recent_scans": [],
                    "availability_samples": [],
                    "security_checks": [],
                    "pagespeed_results": [],
                    "seo_results": [],
                    "rca": [],
                    "ai_insights": [],
                    "host_telemetry": {
                        "sample_count": len(host_metrics),
                        "agents": [{"name": agent.name}],
                        "metrics": [
                            {
                                "agent_name": agent.name,
                                "recorded_at": metric.recorded_at.isoformat(),
                                "cpu_percent": metric.cpu_percent,
                                "memory_percent": metric.memory_percent,
                                "disk_percent": metric.disk_percent,
                                "uptime_seconds": metric.uptime_seconds,
                            }
                            for metric in reversed(host_metrics)
                        ],
                        "latest": {
                            "cpu_percent": latest.cpu_percent if latest else None,
                            "memory_percent": latest.memory_percent if latest else None,
                            "disk_percent": latest.disk_percent if latest else None,
                            "uptime_seconds": latest.uptime_seconds if latest else None,
                            "recorded_at": latest.recorded_at.isoformat() if latest else None,
                        },
                        "resource_anomalies": [],
                        "forecasts": [],
                    },
                    "ml_anomalies": [],
                    "forecasts": [],
                }
            )
    normalized_dates = [
        value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)
        for value in period_dates
    ]
    reporting_period = (
        {"start": min(normalized_dates).isoformat(), "end": max(normalized_dates).isoformat()}
        if normalized_dates
        else {"start": None, "end": None}
    )
    report = Report(
        user_id=user.id,
        website_id=body.website_id,
        title=body.title or "Website health report",
        content={
            "generated_at": datetime.now(UTC).isoformat(),
            "reporting_period": reporting_period,
            "sections": sections,
        },
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return {"id": str(report.id), "title": report.title, "created_at": report.created_at, "content": report.content}


@router.get("/reports")
def list_reports(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    rows = db.scalars(select(Report).where(Report.user_id == user.id).order_by(Report.created_at.desc()).limit(30)).all()
    return [{"id": str(row.id), "title": row.title, "created_at": row.created_at, "website_id": str(row.website_id) if row.website_id else None} for row in rows]


@router.get("/reports/{report_id}")
def get_report(report_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    row = _owned_report(report_id, user, db)
    return {"id": str(row.id), "title": row.title, "created_at": row.created_at, "content": row.content}


def _owned_report(report_id: uuid.UUID, user: User, db: Session) -> Report:
    row = db.get(Report, report_id)
    if row is None or row.user_id != user.id:
        raise HTTPException(status_code=404, detail="Report not found")
    return row


@router.get("/reports/{report_id}/pdf")
def download_report_pdf(report_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    row = _owned_report(report_id, user, db)
    filename = report_filename(row.title, "pdf")
    return Response(
        content=render_report_pdf(row.title, row.created_at, row.content),
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/reports/{report_id}/csv")
def download_report_csv(report_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> Response:
    row = _owned_report(report_id, user, db)
    filename = report_filename(row.title, "csv")
    return Response(
        content=render_report_csv(row.content),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post("/agents", status_code=201)
def create_agent(body: AgentCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    if body.website_id:
        site = db.get(Website, body.website_id)
        if site is None or site.is_simulated or site.user_id != user.id:
            raise HTTPException(status_code=404, detail="Website not found")
    token = new_token()
    agent = MonitoringAgent(user_id=user.id, website_id=body.website_id, name=body.name.strip(), token_hash=hash_token(token))
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return {
        "id": str(agent.id),
        "name": agent.name,
        "website_id": str(agent.website_id) if agent.website_id else None,
        "token": token,
        "note": "Store this token now. It is only shown once.",
    }


@router.get("/agents")
def list_agents(user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> list[dict]:
    latest = (
        select(
            AgentMetric.agent_id.label("agent_id"),
            AgentMetric.recorded_at.label("recorded_at"),
            AgentMetric.cpu_percent.label("cpu_percent"),
            AgentMetric.memory_percent.label("memory_percent"),
            AgentMetric.disk_percent.label("disk_percent"),
            AgentMetric.uptime_seconds.label("uptime_seconds"),
            AgentMetric.network.label("network"),
            func.row_number().over(
                partition_by=AgentMetric.agent_id,
                order_by=(AgentMetric.recorded_at.desc(), AgentMetric.id.desc()),
            ).label("position"),
        )
        .join(MonitoringAgent, MonitoringAgent.id == AgentMetric.agent_id)
        .where(MonitoringAgent.user_id == user.id)
        .subquery()
    )
    stmt = (
        select(
            MonitoringAgent,
            Website.name,
            latest.c.recorded_at,
            latest.c.cpu_percent,
            latest.c.memory_percent,
            latest.c.disk_percent,
            latest.c.uptime_seconds,
            latest.c.network,
        )
        .outerjoin(Website, Website.id == MonitoringAgent.website_id)
        .outerjoin(latest, and_(latest.c.agent_id == MonitoringAgent.id, latest.c.position == 1))
        .where(
            MonitoringAgent.user_id == user.id,
            or_(MonitoringAgent.website_id.is_(None), Website.user_id == user.id),
        )
        .order_by(MonitoringAgent.created_at.desc())
    )
    rows = db.execute(stmt).all()
    return [
        {
            "id": str(agent.id),
            "name": agent.name,
            "website_id": str(agent.website_id) if agent.website_id else None,
            "website_name": website_name,
            "last_seen_at": agent.last_seen_at,
            "status": _agent_status(agent.last_seen_at, agent.revoked_at),
            "revoked": agent.revoked_at is not None,
            "cpu_percent": cpu_percent,
            "memory_percent": memory_percent,
            "disk_percent": disk_percent,
            "uptime_seconds": uptime_seconds,
            "network": network or {},
            "latest_recorded_at": recorded_at,
        }
        for agent, website_name, recorded_at, cpu_percent, memory_percent, disk_percent, uptime_seconds, network in rows
    ]


def _agent_status(last_seen_at: datetime | None, revoked_at: datetime | None) -> str:
    if revoked_at is not None:
        return "revoked"
    if last_seen_at is None:
        return "not-connected"
    if last_seen_at.tzinfo is None:
        last_seen_at = last_seen_at.replace(tzinfo=UTC)
    age_seconds = (datetime.now(UTC) - last_seen_at).total_seconds()
    if age_seconds <= 120:
        return "connected"
    if age_seconds <= 300:
        return "stale"
    return "offline"


def _owned_agent(db: Session, agent_id: uuid.UUID, user: User) -> MonitoringAgent | None:
    return db.scalars(
        select(MonitoringAgent)
        .outerjoin(Website, Website.id == MonitoringAgent.website_id)
        .where(
            MonitoringAgent.id == agent_id,
            MonitoringAgent.user_id == user.id,
            or_(MonitoringAgent.website_id.is_(None), Website.user_id == user.id),
        )
    ).first()


@router.get("/agents/{agent_id}/metrics")
def agent_metrics(
    agent_id: uuid.UUID,
    hours: int = Query(default=24, ge=1, le=720),
    limit: int = Query(default=500, ge=1, le=500),
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    agent = _owned_agent(db, agent_id, user)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    cutoff = datetime.now(UTC) - timedelta(hours=hours)
    filters = (AgentMetric.agent_id == agent.id, AgentMetric.recorded_at >= cutoff)
    count = db.scalar(select(func.count(AgentMetric.id)).where(*filters)) or 0
    if limit == 1:
        metrics = db.scalars(
            select(AgentMetric)
            .where(*filters)
            .order_by(AgentMetric.recorded_at.desc(), AgentMetric.id.desc())
            .limit(1)
        ).all()
        metrics.reverse()
    else:
        stride = max(1, ceil(count / (limit - 1)))
        ranked = (
            select(
                AgentMetric.id.label("id"),
                func.row_number().over(order_by=(AgentMetric.recorded_at.asc(), AgentMetric.id.asc())).label("position"),
            )
            .where(*filters)
            .subquery()
        )
        metrics = db.scalars(
            select(AgentMetric)
            .join(ranked, ranked.c.id == AgentMetric.id)
            .where(or_(ranked.c.position == count, (ranked.c.position - 1) % stride == 0))
            .order_by(AgentMetric.recorded_at.asc(), AgentMetric.id.asc())
            .limit(limit)
        ).all()
    return {
        "agent": {
            "id": str(agent.id),
            "name": agent.name,
            "website_id": str(agent.website_id) if agent.website_id else None,
            "last_seen_at": agent.last_seen_at,
            "status": _agent_status(agent.last_seen_at, agent.revoked_at),
            "revoked": agent.revoked_at is not None,
        },
        "points": [
            {
                "recorded_at": row.recorded_at,
                "cpu_percent": row.cpu_percent,
                "memory_percent": row.memory_percent,
                "disk_percent": row.disk_percent,
                "uptime_seconds": row.uptime_seconds,
                "network": row.network,
            }
            for row in metrics
        ],
    }


@router.get("/agents/download", include_in_schema=False)
def download_agent() -> FileResponse:
    source = Path(__file__).resolve().parents[1] / "monitoring_agent.py"
    return FileResponse(source, media_type="text/x-python", filename="rootlens_monitoring_agent.py")


@router.post("/agents/{agent_id}/rotate")
def rotate_agent(agent_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    agent = _owned_agent(db, agent_id, user)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    token = new_token()
    agent.token_hash = hash_token(token)
    agent.revoked_at = None
    db.commit()
    return {"id": str(agent.id), "token": token}


@router.post("/agents/{agent_id}/revoke")
def revoke_agent(agent_id: uuid.UUID, user: User = Depends(get_current_user), db: Session = Depends(get_db)) -> dict:
    agent = _owned_agent(db, agent_id, user)
    if agent is None:
        raise HTTPException(status_code=404, detail="Agent not found")
    agent.revoked_at = datetime.now(UTC)
    db.commit()
    return {"detail": "Agent revoked"}


@router.post("/agents/ingest")
def ingest(body: AgentMetricIn, authorization: str | None = Header(default=None), db: Session = Depends(get_db)) -> dict:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail="Agent token is required")
    token = authorization.split(" ", 1)[1].strip()
    agent = db.scalars(
        select(MonitoringAgent)
        .outerjoin(Website, Website.id == MonitoringAgent.website_id)
        .where(
            MonitoringAgent.token_hash == hash_token(token),
            MonitoringAgent.revoked_at.is_(None),
            or_(MonitoringAgent.website_id.is_(None), Website.user_id == MonitoringAgent.user_id),
        )
    ).first()
    if agent is None or agent.revoked_at is not None:
        raise HTTPException(status_code=401, detail="Agent token is invalid")
    recorded_at = body.recorded_at or datetime.now(UTC)
    duplicate = db.scalars(
        select(AgentMetric).where(
            AgentMetric.agent_id == agent.id,
            AgentMetric.recorded_at == recorded_at,
        ).limit(1)
    ).first()
    if duplicate:
        agent.last_seen_at = datetime.now(UTC)
        db.commit()
        return {"detail": "Metric already stored"}
    metric = AgentMetric(
        agent_id=agent.id,
        website_id=agent.website_id,
        recorded_at=recorded_at,
        cpu_percent=body.cpu_percent,
        memory_percent=body.memory_percent,
        disk_percent=body.disk_percent,
        uptime_seconds=body.uptime_seconds,
        network=body.network.model_dump(exclude_none=True),
        processes=[item.model_dump(exclude_none=True) for item in body.processes],
        logs=[item[:500] for item in body.logs[:50]],
    )
    agent.last_seen_at = datetime.now(UTC)
    db.add(metric)
    db.commit()
    _maybe_resource_incident(db, agent, metric)
    return {"detail": "Metric stored"}


def _maybe_resource_incident(db: Session, agent: MonitoringAgent, metric: AgentMetric) -> None:
    if agent.website_id is None:
        return
    cutoff = datetime.now(UTC) - timedelta(minutes=5)
    recent = db.scalars(
        select(AgentMetric)
        .where(AgentMetric.agent_id == agent.id, AgentMetric.recorded_at >= cutoff)
        .order_by(AgentMetric.recorded_at.desc())
        .limit(5)
    ).all()
    if len(recent) < 3:
        return
    breached = []
    breach_counts = {}
    for name, field in (
        ("cpu", "cpu_percent"),
        ("memory", "memory_percent"),
        ("disk", "disk_percent"),
    ):
        values = [getattr(row, field) for row in recent if getattr(row, field) is not None]
        breach_counts[name] = sum(value >= 90 for value in values)
        if len(values) >= 3 and breach_counts[name] >= 3:
            breached.append(name)
    fingerprint = f"agent-resource:{agent.id}"
    website = db.get(Website, agent.website_id)
    if website is None:
        return
    open_resource = db.scalars(
        select(Incident).where(
            Incident.website_id == website.id,
            Incident.fingerprint == fingerprint,
            Incident.status.in_(["open", "acknowledged"]),
            Incident.is_simulated.is_(False),
        )
    ).first()
    if not breached:
        if open_resource:
            open_resource.evidence = {
                **open_resource.evidence,
                "recovery_metrics": {
                    "cpu_percent": metric.cpu_percent,
                    "memory_percent": metric.memory_percent,
                    "disk_percent": metric.disk_percent,
                },
                "recovery_observed_at": metric.recorded_at.isoformat(),
            }
            open_resource.status = "resolved"
            open_resource.resolved_at = datetime.now(UTC)
            db.add(open_resource)
            db.add(IncidentEvent(
                incident_id=open_resource.id,
                event_type="resolved",
                message="Sustained resource usage dropped below the configured threshold.",
                actor="detector",
            ))
            user = db.get(User, website.user_id)
            if user:
                from app.services.notifications import queue_notification
                queue_notification(
                    db,
                    user=user,
                    event_key=f"incident:{open_resource.id}:recovered",
                    event_type="recovery",
                    subject=f"RootLens: resource incident recovered - {agent.name}",
                    body=f"The sustained resource overload for agent '{agent.name}' on {website.name} has recovered.",
                    incident_id=open_resource.id,
                    agent_id=agent.id,
                    website_id=website.id,
                )
            db.commit()
        return
    if open_resource:
        open_resource.evidence = {**open_resource.evidence, "latest": {"cpu_percent": metric.cpu_percent, "memory_percent": metric.memory_percent, "disk_percent": metric.disk_percent}}
        db.commit()
        return
    severity = "critical" if any([
        (metric.cpu_percent or 0) >= 95,
        (metric.memory_percent or 0) >= 95,
        (metric.disk_percent or 0) >= 95,
    ]) else "high"
    from app.models import ScanJob
    from app.services.detection.rules import Detection
    from app.services.monitoring import _upsert_incident

    job = ScanJob(website_id=website.id, user_id=website.user_id, trigger="agent", status="succeeded", started_at=datetime.now(UTC), finished_at=datetime.now(UTC))
    db.add(job)
    db.flush()
    detection = Detection(
        category="resource",
        severity=severity,
        title="Sustained host resource overload",
        symptoms=[f"Agent {agent.name} reported high {', '.join(breached)} usage for at least 3 real samples."],
        evidence={
            "cpu_percent": metric.cpu_percent,
            "memory_percent": metric.memory_percent,
            "disk_percent": metric.disk_percent,
            "resource_threshold_percent": 90,
            "samples_required": 3,
            "observed_samples": len(recent),
            "breached_metrics": breached,
            "breach_counts": breach_counts,
        },
        fingerprint=fingerprint,
    )
    incident = _upsert_incident(db, website, job, detection, None, None, detection.evidence)
    user = db.get(User, website.user_id)
    if user:
        from app.services.notifications import queue_notification
        queue_notification(
            db,
            user=user,
            event_key=f"incident:{incident.id}:opened",
            event_type="resource_overload",
            subject=f"RootLens: {severity} resource overload - {agent.name}",
            body=f"Agent '{agent.name}' sustained {', '.join(breached)} usage above 90% for at least 3 samples on {website.name}.",
            incident_id=incident.id,
            agent_id=agent.id,
            website_id=website.id,
        )
    db.commit()


@router.get("/health/deps")
def dependency_health() -> dict:
    redis_ok = False
    try:
        import redis

        client = redis.Redis.from_url(get_settings_safe(), socket_connect_timeout=1)
        redis_ok = bool(client.ping())
    except Exception:
        redis_ok = False
    return {"redis": redis_ok}


def get_settings_safe() -> str:
    from app.core.config import get_settings

    return get_settings().celery_broker_url
