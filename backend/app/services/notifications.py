from __future__ import annotations

import html
import smtplib
import uuid
from datetime import UTC, datetime
from email.message import EmailMessage
from statistics import median
from urllib.parse import urlsplit
from typing import Any

import httpx
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models import (
    AgentMetric,
    AiRecommendation,
    AvailabilityMeasurement,
    Incident,
    MonitoringAgent,
    NotificationDelivery,
    PerformanceResult,
    RcaAnalysis,
    SecurityResult,
    User,
    Website,
)
from app.services.notification_templates import NotificationView, render_notification


def _app_base_url() -> str | None:
    settings = get_settings()
    candidates = [settings.public_app_url.strip()] if settings.public_app_url.strip() else []
    candidates.extend(settings.cors_origin_list)
    for candidate in candidates:
        parts = urlsplit(candidate)
        if (
            parts.scheme not in {"https", "http"}
            or not parts.netloc
            or parts.username
            or parts.password
            or parts.query
            or parts.fragment
        ):
            continue
        if settings.is_production and parts.scheme != "https":
            continue
        if parts.scheme == "http" and not (parts.hostname or "").lower() in {"localhost", "127.0.0.1"}:
            continue
        return candidate.rstrip("/")
    return None


def _as_text(value: Any) -> str | None:
    if isinstance(value, str):
        return value.strip() or None
    if isinstance(value, dict):
        for key in ("action", "step", "title", "description", "message", "text", "summary", "name"):
            candidate = value.get(key)
            if isinstance(candidate, str) and candidate.strip():
                return candidate.strip()
    return None


def _text_items(value: Any) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    result: list[str] = []
    for item in value:
        text = _as_text(item)
        if text and text not in result:
            result.append(text[:1000])
    return tuple(result[:12])


def _rca_findings(value: Any) -> tuple[str, ...]:
    if not isinstance(value, (list, tuple)):
        return ()
    findings: list[str] = []
    for item in value:
        if not isinstance(item, dict):
            text = _as_text(item)
            if text:
                findings.append(text[:1000])
            continue
        title = _as_text(item) or "Saved RCA finding"
        details = []
        explanation = item.get("explanation")
        if isinstance(explanation, str) and explanation.strip():
            title = f"{title}: {explanation.strip()}"
        if item.get("status") is not None:
            details.append(f"status: {item['status']}")
        if item.get("confidence") is not None:
            details.append(f"confidence: {item['confidence']}")
        evidence = item.get("evidence")
        if evidence is not None:
            evidence_items = _text_items(evidence) if isinstance(evidence, (list, tuple)) else tuple(_flatten_evidence(evidence))
            if evidence_items:
                details.append(f"saved evidence: {'; '.join(evidence_items[:3])}")
        if details:
            title = f"{title} ({'; '.join(details)})"
        findings.append(title[:1000])
    return tuple(dict.fromkeys(findings))[:8]


def _flatten_evidence(value: Any, prefix: str = "") -> list[str]:
    result: list[str] = []
    if isinstance(value, dict):
        for key, nested in value.items():
            if key in {"latest", "latest_metrics", "recovery_metrics"}:
                continue
            result.extend(_flatten_evidence(nested, f"{prefix}{key}: "))
    elif isinstance(value, (list, tuple)):
        for item in value[:10]:
            result.extend(_flatten_evidence(item, prefix))
    elif value is not None and not isinstance(value, (bytes, bytearray)):
        text = str(value).strip()
        if text:
            result.append(f"{prefix}{text}"[:700])
    return result[:20]


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _metric_values(metric: AgentMetric | None) -> dict[str, Any]:
    if metric is None:
        return {}
    return {
        "cpu_percent": metric.cpu_percent,
        "memory_percent": metric.memory_percent,
        "disk_percent": metric.disk_percent,
    }


def _notification_view(
    db: Session,
    *,
    user: User,
    event_type: str,
    subject: str,
    body: str,
    incident_id: uuid.UUID | None,
    agent_id: uuid.UUID | None,
    website_id: uuid.UUID | None,
    occurred_at: datetime | None = None,
    status_override: str | None = None,
    severity_override: str | None = None,
    category_override: str | None = None,
    extra_evidence: dict[str, Any] | None = None,
) -> NotificationView:
    incident = db.get(Incident, incident_id) if incident_id else None
    if incident_id and (incident is None or incident.user_id != user.id or incident.is_simulated):
        raise ValueError("Notification incident is unavailable for this account")
    if incident:
        if website_id and website_id != incident.website_id:
            raise ValueError("Notification website does not match the incident")
        website_id = incident.website_id

    website = db.get(Website, website_id) if website_id else None
    if website_id and (website is None or website.user_id != user.id or website.is_simulated):
        raise ValueError("Notification website is unavailable for this account")

    agent = db.get(MonitoringAgent, agent_id) if agent_id else None
    if agent_id and (agent is None or agent.user_id != user.id or agent.revoked_at is not None):
        raise ValueError("Notification agent is unavailable for this account")
    if agent and website and agent.website_id != website.id:
        raise ValueError("Notification agent does not belong to the website")
    if agent and agent.website_id and website is None:
        linked_website = db.get(Website, agent.website_id)
        if linked_website and linked_website.user_id == user.id and not linked_website.is_simulated:
            website = linked_website

    evidence: dict[str, Any] = {}
    if incident and isinstance(incident.evidence, dict):
        evidence.update(incident.evidence)
    if extra_evidence:
        evidence.update(extra_evidence)
    category = incident.category if incident else (category_override or event_type)
    severity = incident.severity if incident else severity_override
    status = incident.status if incident else (status_override or ("Resolved" if event_type == "recovery" else "Open"))
    if event_type == "anomaly" and not incident:
        status = status_override or "Statistical signal only; not an incident"

    occurred = occurred_at or datetime.now(UTC)
    if incident:
        occurred = incident.resolved_at if event_type == "recovery" and incident.resolved_at else incident.detected_at
    summary = body.strip() or subject.strip()
    rca: RcaAnalysis | None = None
    ai: AiRecommendation | None = None
    if incident:
        rca = db.scalars(
            select(RcaAnalysis)
            .where(RcaAnalysis.incident_id == incident.id)
            .order_by(RcaAnalysis.created_at.desc())
            .limit(1)
        ).first()
        ai = db.scalars(
            select(AiRecommendation)
            .where(
                AiRecommendation.incident_id == incident.id,
                AiRecommendation.user_id == user.id,
                AiRecommendation.is_simulated.is_(False),
            )
            .order_by(AiRecommendation.created_at.desc())
            .limit(1)
        ).first()
        if rca and rca.observed_problem:
            summary = rca.observed_problem
        elif incident.title:
            summary = incident.title

    current_metrics: dict[str, Any] = {}
    baseline_metrics: dict[str, Any] = {}
    thresholds: dict[str, Any] = {}
    deviations: dict[str, Any] = {}
    before_metrics: dict[str, Any] = {}
    after_metrics: dict[str, Any] = {}

    site_check_categories = {"availability", "dns", "http_error", "latency", "performance", "tls"}
    anomaly_metric = evidence.get("metric")
    if website and (
        category in site_check_categories
        or (event_type == "anomaly" and anomaly_metric == "response_time_ms")
    ):
        availability = db.scalars(
            select(AvailabilityMeasurement)
            .where(
                AvailabilityMeasurement.website_id == website.id,
                AvailabilityMeasurement.is_simulated.is_(False),
            )
            .order_by(AvailabilityMeasurement.checked_at.desc())
            .limit(21)
        ).all()
        if availability:
            latest = availability[0]
            current_metrics.update(
                {
                    "website_up": latest.is_up,
                    "http_status": latest.http_status,
                    "response_time_ms": latest.response_time_ms,
                    "dns_ok": latest.dns_ok,
                    "tls_valid": latest.tls_valid,
                }
            )
            previous_times = [row.response_time_ms for row in availability[1:] if row.response_time_ms is not None]
            if previous_times:
                baseline_metrics["response_time_baseline_ms"] = median(previous_times)
                baseline_metrics["baseline_sample_count"] = len(previous_times)
                if latest.response_time_ms is not None:
                    deviations["response_time_change_ms"] = latest.response_time_ms - median(previous_times)

    if website and category in {"availability", "dns", "tls"}:
        security = db.scalars(
            select(SecurityResult)
            .where(
                SecurityResult.website_id == website.id,
                SecurityResult.is_simulated.is_(False),
            )
            .order_by(SecurityResult.checked_at.desc())
            .limit(1)
        ).first()
        if security:
            current_metrics.update(
                {
                    "https_available": security.https_available,
                    "certificate_valid": security.cert_valid,
                    "certificate_days_until_expiry": security.days_until_expiry,
                    "certificate_expires_at": security.cert_expires_at,
                    "certificate_issuer": security.cert_issuer,
                }
            )
            if security.findings:
                current_metrics["security_findings"] = _text_items(security.findings)

    if website and category == "performance":
        performance = db.scalars(
            select(PerformanceResult)
            .where(
                PerformanceResult.website_id == website.id,
                PerformanceResult.is_simulated.is_(False),
                PerformanceResult.available.is_(True),
            )
            .order_by(PerformanceResult.fetched_at.desc())
            .limit(2)
        ).all()
        if performance:
            latest_performance = performance[0]
            current_metrics.update(
                {
                    "pagespeed_score": latest_performance.performance_score,
                    "accessibility_score": latest_performance.accessibility_score,
                    "seo_score": latest_performance.seo_score,
                    "best_practices_score": latest_performance.best_practices_score,
                    "lcp_ms": latest_performance.lcp_ms,
                    "cls": latest_performance.cls,
                    "inp_ms": latest_performance.inp_ms,
                    "fcp_ms": latest_performance.fcp_ms,
                    "tbt_ms": latest_performance.tbt_ms,
                }
            )
            if latest_performance.opportunities:
                current_metrics["pagespeed_opportunities"] = _text_items(latest_performance.opportunities)
            if len(performance) > 1:
                baseline_metrics["previous_pagespeed_score"] = performance[1].performance_score
                if performance[0].performance_score is not None and performance[1].performance_score is not None:
                    deviations["pagespeed_score_points"] = performance[0].performance_score - performance[1].performance_score

    agent_metrics: list[AgentMetric] = []
    if agent:
        agent_metrics = db.scalars(
            select(AgentMetric)
            .where(AgentMetric.agent_id == agent.id)
            .order_by(AgentMetric.recorded_at.desc())
            .limit(21)
        ).all()
        if agent_metrics:
            current_metrics.update(_metric_values(agent_metrics[0]))
            prior_metrics = agent_metrics[1:]
            for name in ("cpu_percent", "memory_percent", "disk_percent"):
                samples = [getattr(row, name) for row in prior_metrics if getattr(row, name) is not None]
                if samples:
                    baseline_metrics[f"{name[:-8]}_baseline_percent"] = median(samples)
            if event_type == "recovery" and len(agent_metrics) > 1:
                before_metrics = _metric_values(agent_metrics[1])
                after_metrics = _metric_values(agent_metrics[0])

    for key in (
        "threshold_ms",
        "threshold_points",
        "resource_threshold_percent",
        "samples_required",
        "observed_samples",
        "offline_threshold_seconds",
        "breached_metrics",
        "breach_counts",
        "confirmation_rule",
    ):
        if evidence.get(key) is not None:
            thresholds[key] = evidence[key]
    for key in ("deviation_ms", "deviation_points"):
        if evidence.get(key) is not None:
            deviations[key] = evidence[key]
    if evidence.get("response_time_ms") is not None:
        current_metrics.setdefault("incident_response_time_ms", evidence["response_time_ms"])
    if evidence.get("baseline_ms") is not None:
        baseline_metrics.setdefault("incident_response_time_baseline_ms", evidence["baseline_ms"])
    if evidence.get("current") is not None:
        current_metrics.setdefault("incident_current_value", evidence["current"])
    if evidence.get("previous") is not None:
        baseline_metrics.setdefault("incident_previous_value", evidence["previous"])
        if isinstance(evidence.get("current"), (int, float)) and isinstance(evidence.get("previous"), (int, float)):
            deviations.setdefault("incident_value_change", evidence["current"] - evidence["previous"])
    anomaly_metric = evidence.get("metric")
    if evidence.get("value") is not None:
        current_metrics.setdefault(anomaly_metric if isinstance(anomaly_metric, str) else "anomaly_value", evidence["value"])
    if evidence.get("baseline") is not None:
        if isinstance(anomaly_metric, str) and anomaly_metric.endswith("_percent"):
            baseline_key = f"{anomaly_metric[:-8]}_baseline_percent"
        elif isinstance(anomaly_metric, str) and anomaly_metric.endswith("_ms"):
            baseline_key = f"{anomaly_metric[:-3]}_baseline_ms"
        else:
            baseline_key = "anomaly_baseline"
        baseline_metrics.setdefault(baseline_key, evidence["baseline"])
    if evidence.get("score") is not None:
        current_metrics.setdefault("anomaly_score", evidence["score"])
    if evidence.get("method") is not None:
        current_metrics.setdefault("anomaly_method", evidence["method"])
    if evidence.get("sample_count") is not None:
        current_metrics.setdefault("anomaly_sample_count", evidence["sample_count"])
    if evidence.get("record_type") is not None:
        current_metrics.setdefault("anomaly_record_type", evidence["record_type"])
    if evidence.get("model_trained") is not None:
        current_metrics.setdefault("anomaly_model_trained", evidence["model_trained"])

    confirmed: tuple[str, ...]
    evidence_label = "Confirmed monitoring evidence"
    if event_type == "anomaly" and not incident:
        evidence_label = "Recorded statistical evidence (not causal proof)"
        confirmed = (
            "A saved anomaly signal was recorded. It is a statistical indicator, not a confirmed incident or root cause.",
        )
    else:
        evidence_lines = list(incident.symptoms or []) if incident else []
        evidence_lines.extend(_flatten_evidence(evidence))
        confirmed = tuple(dict.fromkeys(str(item)[:700] for item in evidence_lines if str(item).strip()))[:20]

    rca_findings: tuple[str, ...] = ()
    hypotheses: list[str] = []
    confidence: str | None = None
    verification_steps: list[str] = []
    recommendations: list[str] = []
    preventive_actions: list[str] = []
    if rca:
        rca_findings = _rca_findings(rca.hypotheses)
        verification_steps.extend(_text_items(rca.verification_steps))
        recommendations.extend(_text_items(rca.recommended_actions))
        preventive_actions.extend(_text_items(rca.preventive_measures))
    if ai and isinstance(ai.content, dict):
        hypotheses.extend(_text_items(ai.content.get("likely_causes")))
        recommendations.extend(_text_items(ai.content.get("troubleshooting_steps")))
        preventive_actions.extend(_text_items(ai.content.get("preventive_actions")))
        if ai.content.get("confidence_note"):
            confidence = str(ai.content["confidence_note"])
    hypotheses = list(dict.fromkeys(hypotheses))[:8]
    recommendations = list(dict.fromkeys(recommendations))[:10]
    preventive_actions = list(dict.fromkeys(preventive_actions))[:10]

    duration_seconds = None
    if event_type == "recovery":
        if incident and incident.resolved_at:
            duration_seconds = max(0.0, (_utc(incident.resolved_at) - _utc(incident.detected_at)).total_seconds())
        elif evidence.get("recovery_duration_seconds") is not None:
            try:
                duration_seconds = max(0.0, float(evidence["recovery_duration_seconds"]))
            except (TypeError, ValueError):
                duration_seconds = None
    if event_type == "recovery" and incident:
        saved_before = (incident.evidence or {}).get("before_metrics")
        if isinstance(saved_before, dict):
            before_metrics = {key: value for key, value in saved_before.items() if value is not None}
        else:
            before_metrics = {
                key: value
                for key, value in (incident.evidence or {}).items()
                if key not in {"latest", "recovery_metrics"} and value is not None
            }
            latest_before = (incident.evidence or {}).get("latest")
            if isinstance(latest_before, dict):
                before_metrics.update(latest_before)
        after_metrics = {
            key: value
            for key, value in (incident.evidence or {}).get("recovery_metrics", {}).items()
            if value is not None
        }
        after_metrics.update(current_metrics)

    app_url = _app_base_url()
    incident_url = f"{app_url}/incidents/{incident.id}" if app_url and incident else None
    return NotificationView(
        event_type=event_type,
        title=incident.title if incident else subject,
        summary=summary,
        category=category,
        severity=severity,
        status=status,
        occurred_at=occurred,
        incident_public_id=incident.public_id if incident else None,
        website_name=website.name if website else None,
        website_url=website.url if website else None,
        agent_name=agent.name if agent else None,
        current_metrics={key: value for key, value in current_metrics.items() if value is not None},
        baseline_metrics={key: value for key, value in baseline_metrics.items() if value is not None},
        thresholds=thresholds,
        deviations={key: value for key, value in deviations.items() if value is not None},
        confirmed_evidence=confirmed,
        evidence_label=evidence_label,
        rca_findings=rca_findings,
        hypotheses=tuple(hypotheses),
        confidence=confidence,
        verification_steps=tuple(dict.fromkeys(verification_steps))[:8],
        recommendations=tuple(recommendations),
        preventive_actions=tuple(preventive_actions),
        duration_seconds=duration_seconds,
        before_metrics={key: value for key, value in before_metrics.items() if value is not None},
        after_metrics={key: value for key, value in after_metrics.items() if value is not None},
        dashboard_url=f"{app_url}/dashboard" if app_url else None,
        incident_url=incident_url,
        reports_url=f"{app_url}/reports" if app_url else None,
        preferences_url=f"{app_url}/settings" if app_url else None,
        logo_url=f"{app_url}/rootlens-logo.png" if app_url else None,
        support_email=get_settings().support_email.strip() or None,
    )


def _message_for_delivery(
    db: Session,
    *,
    user: User,
    event_type: str,
    subject: str,
    body: str,
    incident_id: uuid.UUID | None,
    agent_id: uuid.UUID | None,
    website_id: uuid.UUID | None,
    occurred_at: datetime | None = None,
    status_override: str | None = None,
    severity_override: str | None = None,
    category_override: str | None = None,
    extra_evidence: dict[str, Any] | None = None,
) -> tuple[str, str, str]:
    view = _notification_view(
        db,
        user=user,
        event_type=event_type,
        subject=subject,
        body=body,
        incident_id=incident_id,
        agent_id=agent_id,
        website_id=website_id,
        occurred_at=occurred_at,
        status_override=status_override,
        severity_override=severity_override,
        category_override=category_override,
        extra_evidence=extra_evidence,
    )
    return render_notification(view)


def send_smtp(to_email: str, subject: str, body: str, html_body: str | None = None) -> None:
    settings = get_settings()
    if not settings.smtp_host or not settings.smtp_from:
        raise RuntimeError("SMTP_HOST and SMTP_FROM are not configured")
    message = EmailMessage()
    message["From"] = settings.smtp_from
    message["To"] = to_email
    message["Subject"] = subject
    if settings.notification_reply_to.strip():
        message["Reply-To"] = settings.notification_reply_to.strip()
    message.set_content(body)
    message.add_alternative(
        html_body or f"<html><body><pre>{html.escape(body)}</pre></body></html>",
        subtype="html",
    )
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=20) as smtp:
        if settings.smtp_use_tls:
            smtp.starttls()
        if settings.smtp_username:
            smtp.login(settings.smtp_username, settings.smtp_password)
        smtp.send_message(message)


def send_brevo(to_email: str, subject: str, body: str, html_body: str | None = None) -> None:
    settings = get_settings()
    if not settings.brevo_api_key:
        raise RuntimeError("BREVO_API_KEY is not configured")
    if not settings.brevo_sender_email:
        raise RuntimeError("BREVO_SENDER_EMAIL is not configured")
    payload: dict[str, Any] = {
        "sender": {
            "name": settings.brevo_sender_name or "RootLens",
            "email": settings.brevo_sender_email,
        },
        "to": [{"email": to_email}],
        "subject": subject,
        "textContent": body,
        "htmlContent": html_body or f"<html><body><pre>{html.escape(body)}</pre></body></html>",
    }
    if settings.notification_reply_to.strip():
        payload["replyTo"] = {
            "name": "RootLens Support",
            "email": settings.notification_reply_to.strip(),
        }
    try:
        with httpx.Client(timeout=20, trust_env=False) as client:
            response = client.post(
                "https://api.brevo.com/v3/smtp/email",
                headers={
                    "accept": "application/json",
                    "api-key": settings.brevo_api_key,
                    "content-type": "application/json",
                },
                json=payload,
            )
    except httpx.TimeoutException as exc:
        raise RuntimeError("Brevo request timed out") from exc
    except httpx.HTTPError as exc:
        raise RuntimeError("Brevo request failed") from exc
    if response.status_code == 429:
        raise RuntimeError("Brevo rate limit reached")
    if response.status_code < 200 or response.status_code >= 300:
        raise RuntimeError(f"Brevo API returned HTTP {response.status_code}")


def send_notification(to_email: str, subject: str, body: str, html_body: str | None = None) -> None:
    provider = get_settings().email_provider.strip().lower()
    if provider == "brevo":
        send_brevo(to_email, subject, body, html_body)
    elif provider == "smtp":
        send_smtp(to_email, subject, body, html_body)
    else:
        raise RuntimeError("EMAIL_PROVIDER must be 'brevo' or 'smtp'")


def prepare_legacy_notification(db: Session, row: NotificationDelivery, user: User) -> None:
    """Render queue rows created before HTML bodies were persisted."""
    if row.html_body:
        return
    subject, body, html_body = _message_for_delivery(
        db,
        user=user,
        event_type=row.event_type,
        subject=row.subject,
        body=row.body,
        incident_id=row.incident_id,
        agent_id=row.agent_id,
        website_id=row.website_id,
    )
    row.subject = subject
    row.body = body
    row.html_body = html_body


def queue_notification(
    db: Session,
    *,
    user: User,
    event_key: str,
    event_type: str,
    subject: str,
    body: str,
    incident_id: uuid.UUID | None = None,
    agent_id: uuid.UUID | None = None,
    website_id: uuid.UUID | None = None,
    occurred_at: datetime | None = None,
    status_override: str | None = None,
    severity_override: str | None = None,
    category_override: str | None = None,
    extra_evidence: dict[str, Any] | None = None,
) -> NotificationDelivery | None:
    if not user.notify_email:
        return None
    existing = db.scalars(
        select(NotificationDelivery).where(
            NotificationDelivery.user_id == user.id,
            NotificationDelivery.event_key == event_key,
        )
    ).first()
    if existing:
        return None
    rendered_subject, rendered_body, rendered_html = _message_for_delivery(
        db,
        user=user,
        event_type=event_type,
        subject=subject,
        body=body,
        incident_id=incident_id,
        agent_id=agent_id,
        website_id=website_id,
        occurred_at=occurred_at,
        status_override=status_override,
        severity_override=severity_override,
        category_override=category_override,
        extra_evidence=extra_evidence,
    )
    row = NotificationDelivery(
        user_id=user.id,
        incident_id=incident_id,
        agent_id=agent_id,
        website_id=website_id,
        event_key=event_key,
        event_type=event_type,
        subject=rendered_subject,
        body=rendered_body,
        html_body=rendered_html,
        status="pending",
        attempt_count=0,
        next_attempt_at=datetime.now(UTC),
    )
    db.add(row)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        return None
    return row
