from __future__ import annotations

from datetime import UTC, datetime
from email.message import EmailMessage
from types import SimpleNamespace

import pytest

from app.services import notifications
from app.services.notification_templates import NotificationView, render_notification


def _view(**updates) -> NotificationView:
    values = {
        "event_type": "incident",
        "title": "Availability failure confirmed",
        "summary": "The website failed two consecutive checks.",
        "category": "availability",
        "severity": "high",
        "status": "open",
        "occurred_at": datetime(2026, 6, 3, 10, 30, tzinfo=UTC),
        "incident_public_id": "INC-AB12CD34",
        "website_name": "Storefront",
        "website_url": "https://shop.example.test",
        "agent_name": None,
        "current_metrics": {"website_up": False, "http_status": 503, "response_time_ms": 2500.0},
        "baseline_metrics": {"response_time_baseline_ms": 500.0, "baseline_sample_count": 8},
        "thresholds": {"confirmation_rule": "Failure observed on consecutive checks"},
        "deviations": {"response_time_change_ms": 2000.0},
        "confirmed_evidence": ("Two consecutive checks returned HTTP 503.",),
        "evidence_label": "Confirmed monitoring evidence",
        "rca_findings": (),
        "hypotheses": ("An upstream dependency may be unavailable.",),
        "confidence": "low",
        "verification_steps": (),
        "recommendations": ("Check the upstream service health.",),
        "preventive_actions": ("Add an upstream dependency alert.",),
        "duration_seconds": None,
        "before_metrics": {},
        "after_metrics": {},
        "dashboard_url": "https://app.example.test/dashboard",
        "incident_url": "https://app.example.test/incidents/d6fbabce-527f-4a14-85f6-06ee4f2e9719",
        "reports_url": "https://app.example.test/reports",
        "preferences_url": "https://app.example.test/settings",
        "logo_url": "https://app.example.test/rootlens-logo.png",
        "support_email": "support@example.test",
    }
    values.update(updates)
    return NotificationView(**values)


@pytest.mark.parametrize(
    ("event_type", "category", "expected_label"),
    [
        ("incident", "availability", "Website availability"),
        ("incident", "latency", "Response time"),
        ("incident", "dns", "DNS"),
        ("incident", "tls", "SSL/TLS"),
        ("incident", "resource", "CPU, memory, or disk"),
        ("agent_disconnection", "agent_offline", "Agent offline"),
        ("anomaly", "anomaly", "ML anomaly"),
        ("recovery", "availability", "Monitoring update"),
    ],
)
def test_notification_layouts_cover_monitoring_event_types(event_type, category, expected_label):
    subject, text_body, html_body = render_notification(
        _view(event_type=event_type, category=category)
    )

    assert "Storefront" in subject
    assert expected_label in html_body
    assert "https://shop.example.test" in text_body
    assert "INC-AB12CD34" in html_body
    assert "Confirmed monitoring evidence" in html_body
    assert "AI hypotheses — not confirmed" in html_body
    assert "Corrective actions" in html_body
    assert "View Dashboard" in html_body
    assert "View Incident" in html_body
    assert "View Reports" in html_body
    assert "Manage notification preferences" in html_body
    assert "text/html" not in subject


def test_saved_rca_findings_and_verification_are_separate_from_ai_hypotheses():
    view = _view(
        rca_findings=("Database saturation (status: suspected; confidence: 0.62)",),
        verification_steps=("Compare database wait time against the prior hour.",),
        hypotheses=("A recent query change may be contributing.",),
    )

    _, text_body, html_body = render_notification(view)

    assert "Saved RCA findings (status and confidence as recorded)" in html_body
    assert "Database saturation (status: suspected; confidence: 0.62)" in text_body
    assert "RCA verification steps" in html_body
    assert "AI hypotheses — not confirmed" in html_body
    assert "A recent query change may be contributing." in html_body


def test_standalone_agent_and_recovery_show_real_identity_and_saved_metrics():
    view = _view(
        event_type="recovery",
        category="agent_offline",
        title="Build agent recovered",
        incident_public_id=None,
        incident_url=None,
        website_name=None,
        website_url=None,
        agent_name="Build host 01",
        severity="high",
        status="Resolved",
        duration_seconds=600.0,
        before_metrics={"cpu_percent": 96.0, "memory_percent": 71.0},
        after_metrics={"cpu_percent": 22.0, "memory_percent": 69.0},
    )

    subject, text_body, html_body = render_notification(view)

    assert "Build host 01" in subject
    assert "standalone server agent" in text_body
    assert "Incident ID: Not assigned to this alert" in text_body
    assert "Observed incident duration: 600.00 seconds" in text_body
    assert "Before recovery" in text_body and "After recovery" in text_body
    assert "96.00%" in html_body and "22.00%" in html_body
    assert "View Incident" not in html_body


def test_missing_data_is_explicit_and_html_dynamic_content_is_escaped():
    view = _view(
        title='Outage <img src=x onerror="alert(1)">\nInjected subject',
        summary="<script>not trusted</script>",
        website_name="<b>Customer site</b>",
        current_metrics={},
        baseline_metrics={},
        thresholds={},
        deviations={},
        confirmed_evidence=(),
        hypotheses=(),
        confidence=None,
        recommendations=(),
        preventive_actions=(),
        incident_url="https://app.example.test/incidents/id",
    )

    subject, text_body, html_body = render_notification(view)

    assert "\n" not in subject and "\r" not in subject
    assert "<script>" not in html_body
    assert '<img src=x' not in html_body
    assert "&lt;script&gt;" in html_body
    assert "&lt;b&gt;Customer site&lt;/b&gt;" in html_body
    assert "No current metrics are available." in html_body
    assert "No comparable saved baseline is available." in text_body
    assert "No threshold was recorded for this event." in html_body
    assert "@media only screen" in html_body
    assert 'role="presentation"' in html_body


def test_brevo_sender_builds_text_html_and_reply_to_without_network(monkeypatch):
    captured = {}
    settings = SimpleNamespace(
        brevo_api_key="not-a-real-key",
        brevo_sender_email="alerts@example.test",
        brevo_sender_name="RootLens",
        notification_reply_to="support@example.test",
    )

    class FakeClient:
        def __init__(self, **kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def post(self, url, *, headers, json):
            captured.update(url=url, headers=headers, payload=json)
            return SimpleNamespace(status_code=201)

    monkeypatch.setattr(notifications, "get_settings", lambda: settings)
    monkeypatch.setattr(notifications.httpx, "Client", FakeClient)
    notifications.send_brevo("recipient@example.test", "RootLens: Site", "Plain text", "<p>HTML</p>")

    assert captured["url"] == "https://api.brevo.com/v3/smtp/email"
    assert captured["headers"]["api-key"] == "not-a-real-key"
    assert captured["payload"]["textContent"] == "Plain text"
    assert captured["payload"]["htmlContent"] == "<p>HTML</p>"
    assert captured["payload"]["replyTo"]["email"] == "support@example.test"


def test_production_public_links_require_https(monkeypatch):
    settings = SimpleNamespace(
        public_app_url="http://app.example.test",
        cors_origin_list=["http://localhost:3000"],
        is_production=True,
    )
    monkeypatch.setattr(notifications, "get_settings", lambda: settings)

    assert notifications._app_base_url() is None

    settings.cors_origin_list = ["https://app.example.test"]
    assert notifications._app_base_url() == "https://app.example.test"


def test_smtp_sender_builds_multipart_alternative_and_reply_to(monkeypatch):
    captured: dict[str, EmailMessage] = {}
    settings = SimpleNamespace(
        smtp_host="smtp.example.test",
        smtp_port=587,
        smtp_from="RootLens <alerts@example.test>",
        smtp_use_tls=True,
        smtp_username="",
        smtp_password="",
        notification_reply_to="support@example.test",
    )

    class FakeSMTP:
        def __init__(self, *_args, **_kwargs):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *_args):
            return None

        def starttls(self):
            pass

        def send_message(self, message):
            captured["message"] = message

    monkeypatch.setattr(notifications, "get_settings", lambda: settings)
    monkeypatch.setattr(notifications.smtplib, "SMTP", FakeSMTP)
    notifications.send_smtp("recipient@example.test", "RootLens: Site", "Plain text", "<p>HTML</p>")

    message = captured["message"]
    assert message["Reply-To"] == "support@example.test"
    assert message.get_content_type() == "multipart/alternative"
    parts = list(message.iter_parts())
    assert parts[0].get_content() == "Plain text\n"
    assert parts[1].get_content() == "<p>HTML</p>\n"
