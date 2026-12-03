from __future__ import annotations

import html
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any


@dataclass(frozen=True)
class NotificationView:
    event_type: str
    title: str
    summary: str
    category: str
    severity: str | None
    status: str
    occurred_at: datetime
    incident_public_id: str | None
    website_name: str | None
    website_url: str | None
    agent_name: str | None
    current_metrics: dict[str, Any]
    baseline_metrics: dict[str, Any]
    thresholds: dict[str, Any]
    deviations: dict[str, Any]
    confirmed_evidence: tuple[str, ...]
    evidence_label: str
    rca_findings: tuple[str, ...]
    hypotheses: tuple[str, ...]
    confidence: str | None
    verification_steps: tuple[str, ...]
    recommendations: tuple[str, ...]
    preventive_actions: tuple[str, ...]
    duration_seconds: float | None
    before_metrics: dict[str, Any]
    after_metrics: dict[str, Any]
    dashboard_url: str | None
    incident_url: str | None
    reports_url: str | None
    preferences_url: str | None
    logo_url: str | None
    support_email: str | None


_CATEGORY_LABELS = {
    "agent_offline": "Agent offline",
    "anomaly": "ML anomaly",
    "availability": "Website availability",
    "critical": "Critical incident",
    "dns": "DNS",
    "downtime": "Website availability",
    "http_error": "HTTP error",
    "incident": "Incident",
    "latency": "Response time",
    "performance": "Performance",
    "recovery": "Recovery",
    "resource": "CPU, memory, or disk",
    "resource_overload": "Host resource overload",
    "tls": "SSL/TLS",
}


def _safe_header(value: str, limit: int = 220) -> str:
    return re.sub(r"\s+", " ", value.replace("\r", " ").replace("\n", " ")).strip()[:limit]


def _utc(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _timestamp(value: datetime) -> str:
    return _utc(value).strftime("%Y-%m-%d %H:%M:%S UTC")


def _label(key: str) -> str:
    return key.replace("_", " ").strip().capitalize()


def _value(key: str, value: Any) -> str:
    if value is None:
        return "Unavailable"
    if isinstance(value, bool):
        return "Yes" if value else "No"
    if isinstance(value, datetime):
        return _timestamp(value)
    if isinstance(value, (int, float)):
        suffix = (
            " ms" if key.endswith("_ms")
            else ("%" if "percent" in key else (" seconds" if key.endswith("_seconds") else (" points" if key.endswith("_points") else "")))
        )
        return f"{value:,.2f}{suffix}" if isinstance(value, float) else f"{value:,}{suffix}"
    if isinstance(value, dict):
        return "; ".join(f"{_label(str(k))}: {_value(str(k), v)}" for k, v in value.items()) or "Unavailable"
    if isinstance(value, (list, tuple)):
        return ", ".join(_value(key, item) for item in value) or "Unavailable"
    return str(value)


def _data_table(values: dict[str, Any], *, empty: str) -> str:
    if not values:
        return f'<p style="margin:0;color:#64748b;font-size:14px;line-height:1.55">{html.escape(empty)}</p>'
    rows = "".join(
        "<tr>"
        f'<td style="padding:8px 10px;border-bottom:1px solid #e2e8f0;color:#475569;font-size:13px;width:44%">{html.escape(_label(str(key)))}</td>'
        f'<td style="padding:8px 10px;border-bottom:1px solid #e2e8f0;color:#0f172a;font-size:13px;font-weight:600">{html.escape(_value(str(key), value))}</td>'
        "</tr>"
        for key, value in values.items()
        if value is not None
    )
    if not rows:
        return f'<p style="margin:0;color:#64748b;font-size:14px;line-height:1.55">{html.escape(empty)}</p>'
    return f'<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="border-collapse:collapse">{rows}</table>'


def _list(items: tuple[str, ...], empty: str) -> str:
    if not items:
        return f'<p style="margin:0;color:#64748b;font-size:14px;line-height:1.55">{html.escape(empty)}</p>'
    return '<ul style="margin:0;padding:0 0 0 20px;color:#334155;font-size:14px;line-height:1.65">' + "".join(
        f"<li style=\"padding:0 0 5px\">{html.escape(item)}</li>" for item in items
    ) + "</ul>"


def render_notification(view: NotificationView) -> tuple[str, str, str]:
    """Return a safe subject, plain-text fallback, and responsive HTML message."""
    identity = view.agent_name or view.website_name or "Monitored resource"
    category = _CATEGORY_LABELS.get(view.category, _label(view.category))
    recovery = view.event_type == "recovery"
    heading = "Monitoring update" if recovery else category
    subject = _safe_header(f"RootLens: {identity} — {'recovered' if recovery else category} — {view.title}")

    text_lines = [
        f"RootLens — {heading}",
        f"Monitored {'server' if view.agent_name else 'website'}: {identity}",
    ]
    if view.website_name:
        text_lines.append(f"Website: {view.website_name} ({view.website_url or 'URL unavailable'})")
    elif view.agent_name:
        text_lines.append("Website: Not linked (standalone server agent)")
    text_lines.extend(
        [
            f"Incident ID: {view.incident_public_id or 'Not assigned to this alert'}",
            f"Severity: {view.severity or 'Not assigned'}",
            f"Category: {category}",
            f"Status: {view.status}",
            f"Detected / updated: {_timestamp(view.occurred_at)}",
            "",
            "Summary",
            view.summary or view.title,
            "",
            "Current metrics",
            *([f"- {_label(str(k))}: {_value(str(k), v)}" for k, v in view.current_metrics.items()] or ["- No current metrics available."]),
            "Historical baseline",
            *([f"- {_label(str(k))}: {_value(str(k), v)}" for k, v in view.baseline_metrics.items()] or ["- No comparable saved baseline is available."]),
            "Thresholds",
            *([f"- {_label(str(k))}: {_value(str(k), v)}" for k, v in view.thresholds.items()] or ["- No threshold was recorded for this event."]),
            "Deviation",
            *([f"- {_label(str(k))}: {_value(str(k), v)}" for k, v in view.deviations.items()] or ["- No deviation was calculated."]),
            "",
            view.evidence_label,
            *([f"- {item}" for item in view.confirmed_evidence] or ["- No evidence was saved for this alert."]),
            "",
            "Potential business impact (not measured)",
            "The monitoring data does not measure customer impact; review the linked dashboard for current service status.",
        ]
    )
    if view.hypotheses or view.confidence:
        text_lines.extend(["", "AI hypotheses — not confirmed"])
        text_lines.extend(f"- {item}" for item in view.hypotheses)
        if view.confidence:
            text_lines.append(f"AI confidence: {view.confidence}")
    if view.rca_findings:
        text_lines.extend(["", "Saved RCA findings (status and confidence as recorded)"])
        text_lines.extend(f"- {item}" for item in view.rca_findings)
    if view.verification_steps:
        text_lines.extend(["", "RCA verification steps"])
        text_lines.extend(f"{index}. {item}" for index, item in enumerate(view.verification_steps, 1))
    if view.recommendations:
        text_lines.extend(["", "Corrective actions (saved recommendation order)"])
        text_lines.extend(f"{index}. {item}" for index, item in enumerate(view.recommendations, 1))
    if view.preventive_actions:
        text_lines.extend(["", "Preventive actions"])
        text_lines.extend(f"- {item}" for item in view.preventive_actions)
    if recovery and view.duration_seconds is not None:
        text_lines.extend(["", f"Observed incident duration: {_value('duration_seconds', view.duration_seconds)}"])
    if recovery:
        text_lines.extend(
            [
                "",
                "Before recovery",
                *([f"- {_label(str(k))}: {_value(str(k), v)}" for k, v in view.before_metrics.items()] or ["- No before-recovery metrics were saved."]),
                "After recovery",
                *([f"- {_label(str(k))}: {_value(str(k), v)}" for k, v in view.after_metrics.items()] or ["- No after-recovery metrics were saved."]),
            ]
        )
    text_lines.extend(
        [
            "",
            f"View Dashboard: {view.dashboard_url or 'Unavailable — configure the public application URL'}",
            f"View Incident: {view.incident_url or 'Not available for this alert'}",
            f"Reports: {view.reports_url or 'Unavailable — configure the public application URL'}",
            f"Notification preferences: {view.preferences_url or 'Unavailable — configure the public application URL'}",
            f"Support: {view.support_email or 'Contact your RootLens account administrator.'}",
            "You received this because email notifications are enabled for your RootLens account.",
        ]
    )
    text_body = "\n".join(text_lines)

    severity_color = {
        "critical": "#b91c1c",
        "high": "#c2410c",
        "medium": "#a16207",
        "low": "#0369a1",
    }.get((view.severity or "").lower(), "#475569")
    app_identity = html.escape(identity)
    logo = (
        f'<img src="{html.escape(view.logo_url, quote=True)}" width="40" height="40" alt="RootLens" '
        'style="display:block;width:40px;height:40px;border:0;border-radius:10px">'
        if view.logo_url
        else '<span style="display:inline-block;color:#fff;font-size:16px;font-weight:700">R</span>'
    )
    website_line = ""
    if view.website_name:
        url_text = html.escape(view.website_url or "URL unavailable")
        website_line = (
            '<tr><td style="padding:0 24px 18px;color:#475569;font-size:13px;line-height:1.5">'
            f'<strong>Website:</strong> {html.escape(view.website_name)} · {url_text}</td></tr>'
        )
    elif view.agent_name:
        website_line = (
            '<tr><td style="padding:0 24px 18px;color:#475569;font-size:13px;line-height:1.5">'
            "<strong>Website:</strong> Not linked; this is a standalone server agent.</td></tr>"
        )
    incident_display = html.escape(view.incident_public_id or "Not assigned to this alert")
    badges = (
        f'<span style="display:inline-block;margin:0 6px 6px 0;padding:5px 9px;border-radius:999px;background:{severity_color};'
        f'color:#fff;font-size:11px;font-weight:700;text-transform:uppercase">{html.escape(view.severity or "Not assigned")}</span>'
        f'<span style="display:inline-block;margin:0 6px 6px 0;padding:5px 9px;border-radius:999px;background:#e2e8f0;'
        f'color:#334155;font-size:11px;font-weight:700">{html.escape(view.status)}</span>'
    )
    impact = (
        "Potential impact is not measured by this monitoring signal. Review the current service status before attributing customer impact."
    )
    button_specs = [
        ("View Dashboard", view.dashboard_url, "#4f46e5"),
        ("View Incident", view.incident_url, "#0f172a"),
        ("View Reports", view.reports_url, "#0f766e"),
    ]
    buttons = "".join(
        f'<td align="center" style="padding:4px"><a href="{html.escape(url, quote=True)}" '
        f'style="display:inline-block;padding:11px 15px;border-radius:8px;background:{color};color:#fff;'
        f'font-size:13px;font-weight:700;text-decoration:none">{label}</a></td>'
        for label, url, color in button_specs
        if url
    )
    support = (
        f'<a href="mailto:{html.escape(view.support_email, quote=True)}" style="color:#4f46e5;text-decoration:none">'
        f'{html.escape(view.support_email)}</a>'
        if view.support_email
        else "Contact your RootLens account administrator."
    )
    hypotheses_section = ""
    if view.hypotheses or view.confidence:
        hypotheses_section = (
            '<tr><td style="padding:0 24px 18px"><h2 style="margin:0 0 9px;color:#0f172a;font-size:16px">'
            "AI hypotheses — not confirmed</h2>"
            f'{_list(view.hypotheses, "No saved AI hypotheses are available.")}'
            + (
                f'<p style="margin:8px 0 0;color:#64748b;font-size:12px">Saved AI confidence: {html.escape(view.confidence)}</p>'
                if view.confidence else ""
            )
            + "</td></tr>"
        )
    rca_section = ""
    if view.rca_findings:
        rca_section += (
            '<tr><td style="padding:0 24px 18px"><h2 style="margin:0 0 9px;color:#0f172a;font-size:16px">'
            "Saved RCA findings (status and confidence as recorded)</h2>"
            f'{_list(view.rca_findings, "No saved RCA findings are available.")}</td></tr>'
        )
    if view.verification_steps:
        rca_section += (
            '<tr><td style="padding:0 24px 18px"><h2 style="margin:0 0 9px;color:#0f172a;font-size:16px">'
            "RCA verification steps</h2>"
            f'{_list(view.verification_steps, "No verification steps were saved.")}</td></tr>'
        )
    actions_section = ""
    if view.recommendations:
        actions_section += (
            '<tr><td style="padding:0 24px 18px"><h2 style="margin:0 0 9px;color:#0f172a;font-size:16px">'
            "Corrective actions (saved recommendation order)</h2>"
            f'{_list(view.recommendations, "No corrective actions were saved.")}</td></tr>'
        )
    if view.preventive_actions:
        actions_section += (
            '<tr><td style="padding:0 24px 18px"><h2 style="margin:0 0 9px;color:#0f172a;font-size:16px">'
            "Preventive actions</h2>"
            f'{_list(view.preventive_actions, "No preventive actions were saved.")}</td></tr>'
        )
    recovery_section = ""
    if recovery:
        duration_line = (
            f'<p style="margin:0 0 10px;color:#334155;font-size:14px"><strong>Observed incident duration:</strong> '
            f'{html.escape(_value("duration_seconds", view.duration_seconds))}</p>'
            if view.duration_seconds is not None else ""
        )
        recovery_section = (
            '<tr><td style="padding:0 24px 18px"><h2 style="margin:0 0 9px;color:#0f172a;font-size:16px">'
            f'Recovery details</h2>{duration_line}'
            '<p style="margin:0 0 5px;color:#334155;font-size:13px;font-weight:700">Before recovery</p>'
            f'{_data_table(view.before_metrics, empty="No before-recovery metrics were saved.")}'
            '<p style="margin:12px 0 5px;color:#334155;font-size:13px;font-weight:700">After recovery</p>'
            f'{_data_table(view.after_metrics, empty="No after-recovery metrics were saved.")}</td></tr>'
        )
    logo_block = (
        f'<td width="48" valign="middle" style="padding-right:12px">{logo}</td>'
        '<td valign="middle" style="color:#fff;font-size:18px;font-weight:700;letter-spacing:.2px">RootLens'
        '<div style="margin-top:3px;color:#c7d2fe;font-size:11px;font-weight:400">Monitoring intelligence</div></td>'
    )
    html_body = (
        '<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        '<title>RootLens monitoring notification</title>'
        '<style>@media only screen and (max-width:620px){.email-shell{width:100%!important}.email-pad{padding-left:16px!important;padding-right:16px!important}.email-buttons td{display:block!important;text-align:left!important;padding:5px 0!important}}</style>'
        '</head><body style="margin:0;padding:0;background:#f1f5f9;font-family:Arial,Helvetica,sans-serif;color:#0f172a">'
        '<table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f1f5f9"><tr><td align="center" style="padding:24px 10px">'
        '<table role="presentation" class="email-shell" width="600" cellspacing="0" cellpadding="0" style="width:100%;max-width:600px;background:#fff;border:1px solid #e2e8f0;border-radius:14px;overflow:hidden">'
        f'<tr><td style="padding:20px 24px;background:#111827"><table role="presentation" cellspacing="0" cellpadding="0"><tr>{logo_block}</tr></table></td></tr>'
        f'<tr><td class="email-pad" style="padding:24px 24px 8px"><p style="margin:0 0 7px;color:{severity_color};font-size:11px;font-weight:700;letter-spacing:.09em;text-transform:uppercase">{html.escape(heading)}</p>'
        f'<h1 style="margin:0 0 10px;color:#0f172a;font-size:23px;line-height:1.3">{html.escape(view.title)}</h1>'
        f'<p style="margin:0 0 12px;color:#475569;font-size:14px;line-height:1.5"><strong>Monitored {"server" if view.agent_name else "website"}:</strong> {app_identity}</p>'
        f'{badges}</td></tr>{website_line}'
        '<tr><td class="email-pad" style="padding:0 24px 18px;color:#475569;font-size:13px;line-height:1.55">'
        f'<strong>Incident ID:</strong> {incident_display}<br><strong>Category:</strong> {html.escape(category)}<br>'
        f'<strong>Detected / updated:</strong> {html.escape(_timestamp(view.occurred_at))}</td></tr>'
        '<tr><td class="email-pad" style="padding:0 24px 18px"><table role="presentation" width="100%" cellspacing="0" cellpadding="0" style="background:#f8fafc;border-left:3px solid #4f46e5"><tr><td style="padding:13px 15px">'
        '<h2 style="margin:0 0 6px;color:#0f172a;font-size:15px">Executive summary</h2>'
        f'<p style="margin:0;color:#334155;font-size:14px;line-height:1.6">{html.escape(view.summary or view.title)}</p>'
        '</td></tr></table></td></tr>'
        '<tr><td class="email-pad" style="padding:0 24px 18px"><h2 style="margin:0 0 9px;color:#0f172a;font-size:16px">Current metrics</h2>'
        f'{_data_table(view.current_metrics, empty="No current metrics are available.")}</td></tr>'
        '<tr><td class="email-pad" style="padding:0 24px 18px"><h2 style="margin:0 0 9px;color:#0f172a;font-size:16px">Historical baseline</h2>'
        f'{_data_table(view.baseline_metrics, empty="No comparable saved baseline is available.")}</td></tr>'
        '<tr><td class="email-pad" style="padding:0 24px 18px"><h2 style="margin:0 0 9px;color:#0f172a;font-size:16px">Thresholds &amp; deviation</h2>'
        f'{_data_table(view.thresholds, empty="No threshold was recorded for this event.")}'
        + (
            f'<p style="margin:10px 0 0;color:#334155;font-size:13px;font-weight:700">Deviation</p>{_data_table(view.deviations, empty="No deviation was calculated.")}'
            if view.deviations else ""
        )
        + '</td></tr>'
        f'<tr><td class="email-pad" style="padding:0 24px 18px"><h2 style="margin:0 0 9px;color:#0f172a;font-size:16px">{html.escape(view.evidence_label)}</h2>'
        f'{_list(view.confirmed_evidence, "No evidence was saved for this alert.")}</td></tr>'
        '<tr><td class="email-pad" style="padding:0 24px 18px"><h2 style="margin:0 0 7px;color:#0f172a;font-size:16px">Potential business impact</h2>'
        f'<p style="margin:0;color:#64748b;font-size:13px;line-height:1.55">{html.escape(impact)}</p></td></tr>'
        f'{hypotheses_section}{rca_section}{actions_section}{recovery_section}'
        '<tr><td class="email-pad" style="padding:4px 20px 20px"><table role="presentation" class="email-buttons" align="center" cellspacing="0" cellpadding="0"><tr>'
        f'{buttons}</tr></table></td></tr>'
        '<tr><td style="padding:16px 24px;background:#f8fafc;border-top:1px solid #e2e8f0;color:#64748b;font-size:12px;line-height:1.6">'
        f'<p style="margin:0 0 6px">Questions? {support}</p>'
        + (
            f'<p style="margin:0 0 6px"><a href="{html.escape(view.preferences_url, quote=True)}" style="color:#4f46e5;text-decoration:underline">Manage notification preferences</a></p>'
            if view.preferences_url else ""
        )
        + '<p style="margin:0">You received this because email notifications are enabled for your RootLens account.</p>'
        '</td></tr></table></td></tr></table></body></html>'
    )
    return subject, text_body, html_body
