"""API-level integration tests using FastAPI's TestClient with SQLite.

DATABASE_URL is set to sqlite:// BEFORE any app module is imported so that
the SQLAlchemy engine (created at module level in database.py) uses SQLite.
"""
from __future__ import annotations

import os
import hashlib
import hmac
import uuid
from datetime import UTC, datetime, timedelta

# Must be first — before ANY app import — so get_settings picks it up.
os.environ.setdefault("JWT_SECRET", "test-jwt-secret-key-at-least-32-chars-long")
os.environ.setdefault("JWT_REFRESH_SECRET", "test-refresh-secret-at-least-32-chars")
os.environ["DATABASE_URL"] = "sqlite://"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

# Clear the lru_cache on Settings so the overridden DATABASE_URL is used.
from app.core.config import get_settings  # noqa: E402

get_settings.cache_clear()

from app.core.database import get_db, SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import (  # noqa: E402
    AiRecommendation,
    Anomaly,
    AgentMetric,
    AvailabilityMeasurement,
    Base,
    Incident,
    IncidentEvent,
    MonitoringSchedule,
    MonitoringAgent,
    NotificationDelivery,
    PerformanceResult,
    RcaAnalysis,
    ScanJob,
    SecurityResult,
    SeoResult,
    User,
    Website,
)

# The engine in database.py is now SQLite because of the env override above.
# We just override get_db to use the same SessionLocal (which wraps the SQLite engine).


def _override_get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def test_scheduler_never_claims_legacy_synthetic_websites(client):
    session = _register(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == session["user"]["email"]).one()
        now = datetime.now(UTC)
        live_site = Website(
            user_id=user.id,
            name="Scheduled site",
            url="https://scheduled.example.com",
            hostname="scheduled.example.com",
            monitoring_state="active",
        )
        synthetic_site = Website(
            user_id=user.id,
            name="Old synthetic site",
            url="https://simulation.invalid/scheduled",
            hostname="simulation.invalid",
            monitoring_state="active",
            is_simulated=True,
        )
        db.add_all([live_site, synthetic_site])
        db.flush()
        live_schedule = MonitoringSchedule(website_id=live_site.id, next_run_at=now - timedelta(seconds=1))
        synthetic_schedule = MonitoringSchedule(website_id=synthetic_site.id, next_run_at=now - timedelta(seconds=1))
        db.add_all([live_schedule, synthetic_schedule])
        db.commit()
        live_schedule_id = live_schedule.id
        synthetic_schedule_id = synthetic_schedule.id
    finally:
        db.close()

    from app.services.scheduling import claim_due_schedules

    db = SessionLocal()
    try:
        claimed = claim_due_schedules(db, worker_id="test")
        claimed_ids = {row.id for row in claimed}
        assert live_schedule_id in claimed_ids
        assert synthetic_schedule_id not in claimed_ids
    finally:
        db.close()


app.dependency_overrides[get_db] = _override_get_db


@pytest.fixture(autouse=True)
def reset_db():
    """Recreate tables before each test to guarantee a clean state."""
    from app.core.database import engine as _engine  # import here after cache_clear
    Base.metadata.create_all(bind=_engine)
    yield
    Base.metadata.drop_all(bind=_engine)


@pytest.fixture()
def client():
    with TestClient(app, raise_server_exceptions=True) as c:
        yield c


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

REGISTER_PAYLOAD = {"full_name": "Test User", "email": "test@example.com", "password": "supersecret"}


def _register(client: TestClient, payload: dict | None = None) -> dict:
    r = client.post("/api/v1/auth/register", json=payload or REGISTER_PAYLOAD)
    assert r.status_code == 201, r.text
    return r.json()


def _auth(session: dict) -> dict:
    return {"Authorization": f"Bearer {session['access_token']}"}


def _cloud_headers(secret: str, *, timestamp: int | None = None, nonce: str | None = None) -> dict[str, str]:
    request_timestamp = str(timestamp or int(datetime.now(UTC).timestamp()))
    request_nonce = nonce or uuid.uuid4().hex
    message = f"{request_timestamp}\n{request_nonce}\nPOST\n/internal/cron".encode()
    signature = hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()
    return {
        "X-RootLens-Timestamp": request_timestamp,
        "X-RootLens-Nonce": request_nonce,
        "X-RootLens-Signature": signature,
    }


def _seed_incident(website: Website, is_simulated: bool = False) -> Incident:
    db = SessionLocal()
    try:
        incident = Incident(
            website_id=website.id,
            user_id=website.user_id,
            public_id=f"INC-{uuid.uuid4().hex[:8].upper()}",
            title="Synthetic outage" if is_simulated else "Observed outage",
            category="availability",
            severity="high",
            status="open",
            fingerprint=f"test-{uuid.uuid4().hex}",
            detected_at=datetime.now(UTC),
            symptoms=["Test evidence"],
            evidence={},
            is_simulated=is_simulated,
        )
        db.add(incident)
        db.flush()
        db.add(IncidentEvent(incident_id=incident.id, event_type="opened", message="Test incident", actor="test"))
        db.commit()
        db.refresh(incident)
        return incident
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Auth
# ---------------------------------------------------------------------------


def test_register_creates_user(client):
    body = _register(client)
    assert body["user"]["email"] == "test@example.com"
    assert "access_token" in body
    assert "refresh_token" in body


def test_duplicate_registration_is_rejected(client):
    _register(client)
    r = client.post("/api/v1/auth/register", json=REGISTER_PAYLOAD)
    assert r.status_code == 409


def test_login_valid_credentials(client):
    _register(client)
    r = client.post("/api/v1/auth/login", json={"email": "test@example.com", "password": "supersecret"})
    assert r.status_code == 200
    assert "access_token" in r.json()


def test_login_wrong_password(client):
    _register(client)
    r = client.post("/api/v1/auth/login", json={"email": "test@example.com", "password": "wrongpass"})
    assert r.status_code == 401


def test_refresh_token_rotation(client):
    session = _register(client)
    r = client.post("/api/v1/auth/refresh", json={"refresh_token": session["refresh_token"]})
    assert r.status_code == 200
    new_session = r.json()
    # Refresh token must be rotated (new value)
    assert new_session["refresh_token"] != session["refresh_token"]
    # Old refresh token must now be invalid
    r2 = client.post("/api/v1/auth/refresh", json={"refresh_token": session["refresh_token"]})
    assert r2.status_code == 401


def test_me_requires_auth(client):
    r = client.get("/api/v1/auth/me")
    assert r.status_code == 401


def test_me_returns_profile(client):
    session = _register(client)
    r = client.get("/api/v1/auth/me", headers=_auth(session))
    assert r.status_code == 200
    assert r.json()["email"] == "test@example.com"


def test_update_profile(client):
    session = _register(client)
    r = client.patch("/api/v1/auth/me", json={"full_name": "Updated Name"}, headers=_auth(session))
    assert r.status_code == 200
    assert r.json()["full_name"] == "Updated Name"


def test_logout(client):
    session = _register(client)
    r = client.post("/api/v1/auth/logout", json={"refresh_token": session["refresh_token"]}, headers=_auth(session))
    assert r.status_code == 200


# ---------------------------------------------------------------------------
# Websites
# ---------------------------------------------------------------------------


def test_list_websites_empty(client):
    session = _register(client)
    r = client.get("/api/v1/websites", headers=_auth(session))
    assert r.status_code == 200
    assert r.json() == []


def test_create_website(client):
    session = _register(client)
    r = client.post("/api/v1/websites", json={"name": "Example", "url": "https://example.com"}, headers=_auth(session))
    assert r.status_code == 201
    body = r.json()
    assert body["name"] == "Example"
    assert body["url"] == "https://example.com/"


def test_reject_private_url(client):
    session = _register(client)
    r = client.post("/api/v1/websites", json={"name": "Local", "url": "http://127.0.0.1/"}, headers=_auth(session))
    assert r.status_code == 400


def test_reject_duplicate_url(client):
    session = _register(client)
    client.post("/api/v1/websites", json={"name": "Example", "url": "https://example.com"}, headers=_auth(session))
    r = client.post("/api/v1/websites", json={"name": "Example 2", "url": "https://example.com"}, headers=_auth(session))
    assert r.status_code == 409


def test_delete_website(client):
    session = _register(client)
    created = client.post("/api/v1/websites", json={"name": "To delete", "url": "https://delete.example.com"}, headers=_auth(session)).json()
    r = client.delete(f"/api/v1/websites/{created['id']}", headers=_auth(session))
    assert r.status_code == 200
    listing = client.get("/api/v1/websites", headers=_auth(session)).json()
    assert all(item["id"] != created["id"] for item in listing)


def test_cannot_access_another_users_website(client):
    s1 = _register(client)
    s2 = _register(client, {"full_name": "User 2", "email": "user2@example.com", "password": "supersecret"})
    site = client.post("/api/v1/websites", json={"name": "Mine", "url": "https://mine.example.com"}, headers=_auth(s1)).json()
    r = client.get(f"/api/v1/websites/{site['id']}", headers=_auth(s2))
    assert r.status_code == 404


def test_website_monitoring_toggle(client):
    session = _register(client)
    site = client.post("/api/v1/websites", json={"name": "W", "url": "https://monitor.example.com"}, headers=_auth(session)).json()
    r = client.post(f"/api/v1/websites/{site['id']}/monitoring", json={"state": "active"}, headers=_auth(session))
    assert r.status_code == 200
    assert r.json()["detail"] == "Monitoring is active"


# ---------------------------------------------------------------------------
# Incidents
# ---------------------------------------------------------------------------


def test_list_incidents_empty(client):
    session = _register(client)
    r = client.get("/api/v1/incidents", headers=_auth(session))
    assert r.status_code == 200
    assert r.json() == []


def test_incident_filters_accepted(client):
    session = _register(client)
    site_data = client.post(
        "/api/v1/websites",
        json={"name": "Incident test", "url": "https://incident-test.example.com"},
        headers=_auth(session),
    ).json()
    db = SessionLocal()
    site = db.get(Website, uuid.UUID(site_data["id"]))
    db.close()
    _seed_incident(site)
    r = client.get("/api/v1/incidents?status=open", headers=_auth(session))
    assert r.status_code == 200
    assert len(r.json()) == 1


# ---------------------------------------------------------------------------
# Dashboard and analytics
# ---------------------------------------------------------------------------


def test_dashboard_no_data(client):
    session = _register(client)
    r = client.get("/api/v1/dashboard", headers=_auth(session))
    assert r.status_code == 200
    body = r.json()
    assert body["total_websites"] == 0
    assert body["active_incidents"] == 0


def test_analytics_no_data(client):
    session = _register(client)
    r = client.get("/api/v1/analytics", headers=_auth(session))
    assert r.status_code == 200
    assert r.json()["anomalies"] == []


# ---------------------------------------------------------------------------
# Historical synthetic data and removed simulator routes
# ---------------------------------------------------------------------------


def test_simulator_routes_are_removed(client):
    session = _register(client)
    for method, path, payload in (
        ("get", "/api/v1/simulator/scenarios", None),
        ("get", "/api/v1/simulator/runs", None),
        ("post", "/api/v1/simulator/run", {"scenario": "website_downtime"}),
    ):
        response = getattr(client, method)(path, json=payload, headers=_auth(session)) if payload else getattr(client, method)(path, headers=_auth(session))
        assert response.status_code == 404


def test_incident_acknowledge_and_resolve(client):
    session = _register(client)
    site_data = client.post(
        "/api/v1/websites",
        json={"name": "Incident test", "url": "https://incident-status.example.com"},
        headers=_auth(session),
    ).json()
    db = SessionLocal()
    site = db.get(Website, uuid.UUID(site_data["id"]))
    db.close()
    incident_id = str(_seed_incident(site).id)
    r = client.post(f"/api/v1/incidents/{incident_id}/acknowledge", headers=_auth(session))
    assert r.status_code == 200
    assert r.json()["status"] == "acknowledged"
    r = client.post(f"/api/v1/incidents/{incident_id}/resolve", headers=_auth(session))
    assert r.status_code == 200
    assert r.json()["status"] == "resolved"
    assert r.json()["resolved_at"] is not None


def test_incident_reopen(client):
    session = _register(client)
    site_data = client.post(
        "/api/v1/websites",
        json={"name": "Incident test", "url": "https://incident-reopen.example.com"},
        headers=_auth(session),
    ).json()
    db = SessionLocal()
    site = db.get(Website, uuid.UUID(site_data["id"]))
    db.close()
    incident_id = str(_seed_incident(site).id)
    client.post(f"/api/v1/incidents/{incident_id}/resolve", headers=_auth(session))
    r = client.post(f"/api/v1/incidents/{incident_id}/reopen", headers=_auth(session))
    assert r.status_code == 200
    assert r.json()["status"] == "open"


def test_historical_synthetic_records_are_preserved_but_excluded_from_live_data(client):
    session = _register(client)
    site_data = client.post(
        "/api/v1/websites",
        json={"name": "Live site", "url": "https://live-report.example.com"},
        headers=_auth(session),
    ).json()
    db = SessionLocal()
    synthetic_site_id = None
    try:
        site = db.get(Website, uuid.UUID(site_data["id"]))
        legacy_site = Website(
            user_id=site.user_id,
            name="Legacy synthetic site",
            url="https://simulation.invalid/legacy",
            hostname="simulation.invalid",
            monitoring_state="stopped",
            latest_status="simulated",
            is_simulated=True,
        )
        db.add(legacy_site)
        db.flush()
        synthetic_site_id = legacy_site.id
        now = datetime.now(UTC)
        live_job = ScanJob(
            website_id=site.id,
            user_id=site.user_id,
            trigger="manual",
            status="succeeded",
            started_at=now,
            finished_at=now,
            is_simulated=False,
        )
        synthetic_job = ScanJob(
            website_id=site.id,
            user_id=site.user_id,
            trigger="legacy-synthetic",
            status="succeeded",
            started_at=now,
            finished_at=now,
            is_simulated=True,
        )
        db.add_all([live_job, synthetic_job])
        db.flush()
        db.add_all(
            [
                AvailabilityMeasurement(
                    scan_job_id=live_job.id,
                    website_id=site.id,
                    checked_at=now,
                    is_up=True,
                    confirmed_failure=False,
                    response_time_ms=100,
                    dns_ok=True,
                    is_simulated=False,
                ),
                AvailabilityMeasurement(
                    scan_job_id=synthetic_job.id,
                    website_id=site.id,
                    checked_at=now,
                    is_up=False,
                    confirmed_failure=True,
                    response_time_ms=9000,
                    dns_ok=False,
                    is_simulated=True,
                ),
                Anomaly(
                    website_id=site.id,
                    scan_job_id=live_job.id,
                    metric="response_time_ms",
                    record_type="anomaly",
                    method="statistical",
                    model_trained=False,
                    is_anomaly=False,
                    evidence={},
                    is_simulated=False,
                    detected_at=now,
                ),
                Anomaly(
                    website_id=site.id,
                    scan_job_id=synthetic_job.id,
                    metric="response_time_ms",
                    record_type="anomaly",
                    method="synthetic",
                    model_trained=False,
                    is_anomaly=True,
                    evidence={},
                    is_simulated=True,
                    detected_at=now,
                ),
                PerformanceResult(
                    scan_job_id=synthetic_job.id,
                    website_id=site.id,
                    strategy="mobile",
                    fetched_at=now,
                    available=True,
                    performance_score=1,
                    opportunities=[],
                    is_simulated=True,
                ),
            ]
        )
        db.commit()
        live_incident = Incident(
            website_id=site.id,
            user_id=site.user_id,
            public_id=f"INC-{uuid.uuid4().hex[:8].upper()}",
            title="Live incident",
            category="availability",
            severity="high",
            status="open",
            fingerprint=f"live-{uuid.uuid4().hex}",
            detected_at=now,
            symptoms=[],
            evidence={},
            is_simulated=False,
            scan_job_id=live_job.id,
        )
        synthetic_incident = Incident(
            website_id=site.id,
            user_id=site.user_id,
            public_id=f"INC-{uuid.uuid4().hex[:8].upper()}",
            title="[Synthetic] Historical incident",
            category="availability",
            severity="high",
            status="open",
            fingerprint=f"synthetic-{uuid.uuid4().hex}",
            detected_at=now,
            symptoms=[],
            evidence={},
            is_simulated=True,
            scan_job_id=synthetic_job.id,
        )
        db.add_all([live_incident, synthetic_incident])
        db.commit()
        synthetic_ids = (synthetic_job.id, synthetic_incident.id)
    finally:
        db.close()

    dashboard = client.get("/api/v1/dashboard", headers=_auth(session)).json()
    analytics = client.get("/api/v1/analytics", headers=_auth(session)).json()
    reports = client.post(
        "/api/v1/reports",
        json={"website_id": site_data["id"]},
        headers=_auth(session),
    ).json()["content"]["sections"]
    assert dashboard["total_websites"] == 1
    assert dashboard["uptime_percent"] == 100
    assert dashboard["active_incidents"] == 1
    assert len(analytics["anomalies"]) == 1
    assert analytics["anomalies"][0]["is_simulated"] is False
    assert client.get(
        f"/api/v1/websites/{site_data['id']}/performance",
        headers=_auth(session),
    ).json() == []
    assert reports[0]["samples"] == 1
    assert reports[0]["uptime_percent"] == 100
    assert len(reports[0]["recent_scans"]) == 1
    assert [row["title"] for row in reports[0]["incidents"]] == ["Live incident"]
    assert len(client.get("/api/v1/incidents?simulated=true", headers=_auth(session)).json()) == 1
    assert [row["id"] for row in client.get("/api/v1/websites", headers=_auth(session)).json()] == [site_data["id"]]
    assert client.get(f"/api/v1/websites/{synthetic_site_id}", headers=_auth(session)).status_code == 404

    db = SessionLocal()
    try:
        assert db.get(ScanJob, synthetic_ids[0]) is not None
        assert db.get(Incident, synthetic_ids[1]) is not None
        assert db.get(Website, synthetic_site_id) is not None
    finally:
        db.close()


# ---------------------------------------------------------------------------
# Reports
# ---------------------------------------------------------------------------


def test_create_report_no_websites(client):
    session = _register(client)
    r = client.post("/api/v1/reports", json={"title": "Test report"}, headers=_auth(session))
    assert r.status_code == 200
    body = r.json()
    assert body["title"] == "Test report"
    assert body["content"]["sections"] == []


def test_list_reports(client):
    session = _register(client)
    client.post("/api/v1/reports", json={"title": "Rep 1"}, headers=_auth(session))
    r = client.get("/api/v1/reports", headers=_auth(session))
    assert r.status_code == 200
    assert len(r.json()) >= 1


def test_get_report(client):
    session = _register(client)
    created = client.post("/api/v1/reports", json={"title": "Detail report"}, headers=_auth(session)).json()
    r = client.get(f"/api/v1/reports/{created['id']}", headers=_auth(session))
    assert r.status_code == 200
    assert r.json()["title"] == "Detail report"


def test_reports_are_scoped_to_user_and_website(client):
    owner = _register(client)
    other_user = _register(
        client,
        {"full_name": "User 2", "email": "report-owner@example.com", "password": "supersecret"},
    )
    site = client.post(
        "/api/v1/websites",
        json={"name": "Private site", "url": "https://private-report.example.com"},
        headers=_auth(other_user),
    ).json()
    report = client.post("/api/v1/reports", json={}, headers=_auth(other_user)).json()

    hidden_report = client.get(f"/api/v1/reports/{report['id']}", headers=_auth(owner))
    owner_pdf = client.get(f"/api/v1/reports/{report['id']}/pdf", headers=_auth(other_user))
    owner_csv = client.get(f"/api/v1/reports/{report['id']}/csv", headers=_auth(other_user))
    hidden_pdf = client.get(f"/api/v1/reports/{report['id']}/pdf", headers=_auth(owner))
    hidden_csv = client.get(f"/api/v1/reports/{report['id']}/csv", headers=_auth(owner))
    foreign_site_report = client.post(
        "/api/v1/reports",
        json={"website_id": site["id"]},
        headers=_auth(owner),
    )
    assert hidden_report.status_code == 404
    assert owner_pdf.status_code == 200
    assert owner_pdf.content.startswith(b"%PDF-")
    assert "attachment" in owner_pdf.headers["content-disposition"]
    assert owner_csv.status_code == 200
    assert "text/csv" in owner_csv.headers["content-type"]
    assert hidden_pdf.status_code == 404
    assert hidden_csv.status_code == 404
    assert foreign_site_report.status_code == 404


def test_report_snapshot_includes_saved_metrics_and_evidence(client):
    session = _register(client)
    site_data = client.post(
        "/api/v1/websites",
        json={"name": "Report metrics site", "url": "https://metrics.example.com"},
        headers=_auth(session),
    ).json()
    now = datetime.now(UTC)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == session["user"]["email"]).one()
        site = db.get(Website, uuid.UUID(site_data["id"]))
        job = ScanJob(
            website_id=site.id,
            user_id=user.id,
            trigger="manual",
            status="succeeded",
            started_at=now,
            finished_at=now,
        )
        db.add(job)
        db.flush()
        incident = Incident(
            website_id=site.id,
            user_id=user.id,
            public_id=f"INC-{uuid.uuid4().hex[:8].upper()}",
            title="Stored availability failure",
            category="availability",
            severity="high",
            status="open",
            fingerprint=f"report-{uuid.uuid4().hex}",
            detected_at=now,
            symptoms=["HTTP 503 observed"],
            evidence={"http_status": 503},
            scan_job_id=job.id,
        )
        db.add(incident)
        db.flush()
        agent = MonitoringAgent(
            user_id=user.id,
            website_id=site.id,
            name="Report test agent",
            token_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        )
        db.add(agent)
        db.flush()
        db.add_all(
            [
                AvailabilityMeasurement(
                    scan_job_id=job.id,
                    website_id=site.id,
                    checked_at=now,
                    is_up=True,
                    confirmed_failure=False,
                    http_status=200,
                    response_time_ms=125,
                    dns_ok=True,
                    tls_valid=True,
                ),
                SecurityResult(
                    scan_job_id=job.id,
                    website_id=site.id,
                    checked_at=now,
                    https_available=True,
                    redirects_to_https=True,
                    cert_valid=True,
                    days_until_expiry=45,
                    headers={"strict-transport-security": "max-age=31536000"},
                    findings=[],
                ),
                SeoResult(
                    scan_job_id=job.id,
                    website_id=site.id,
                    checked_at=now,
                    title="Stored report page",
                    h1_count=1,
                    robots_txt_present=True,
                    sitemap_present=True,
                ),
                PerformanceResult(
                    scan_job_id=job.id,
                    website_id=site.id,
                    strategy="mobile",
                    fetched_at=now,
                    available=True,
                    performance_score=88,
                    accessibility_score=92,
                    seo_score=95,
                    best_practices_score=90,
                    lcp_ms=1200,
                    cls=0.05,
                    inp_ms=90,
                    fcp_ms=800,
                    tbt_ms=30,
                    opportunities=[],
                ),
                Anomaly(
                    website_id=site.id,
                    scan_job_id=job.id,
                    metric="response_time_ms",
                    record_type="anomaly",
                    method="statistical",
                    model_trained=False,
                    score=0.2,
                    is_anomaly=True,
                    value=125,
                    baseline=90,
                    evidence={"sample_count": 1},
                    detected_at=now,
                ),
                Anomaly(
                    website_id=site.id,
                    scan_job_id=job.id,
                    metric="response_time_ms",
                    record_type="forecast",
                    method="linear",
                    model_trained=False,
                    is_anomaly=False,
                    value=140,
                    evidence={"horizon": "next sample"},
                    detected_at=now,
                ),
                AgentMetric(
                    agent_id=agent.id,
                    website_id=site.id,
                    recorded_at=now,
                    cpu_percent=25,
                    memory_percent=40,
                    disk_percent=55,
                    uptime_seconds=3600,
                    network={},
                    processes=[],
                    logs=[],
                ),
                RcaAnalysis(
                    incident_id=incident.id,
                    observed_problem="The saved check returned HTTP 503.",
                    hypotheses=["The origin may be temporarily unavailable."],
                    verification_steps=["Check the origin server logs."],
                    recommended_actions=["Verify the origin health."],
                    preventive_measures=[],
                ),
                AiRecommendation(
                    website_id=site.id,
                    incident_id=incident.id,
                    user_id=user.id,
                    source="gemini",
                    kind="incident",
                    content={"recommendations": ["Review the origin response."]},
                ),
            ]
        )
        db.commit()
    finally:
        db.close()

    response = client.post("/api/v1/reports", json={"website_id": site_data["id"]}, headers=_auth(session))
    assert response.status_code == 200
    section = response.json()["content"]["sections"][0]
    assert section["availability_samples"][0]["response_time_ms"] == 125
    assert section["security_checks"][0]["cert_valid"] is True
    assert section["pagespeed_results"][0]["performance_score"] == 88
    assert section["seo_results"][0]["title"] == "Stored report page"
    assert section["incidents"][0]["evidence"]["http_status"] == 503
    assert section["rca"][0]["verification_steps"] == ["Check the origin server logs."]
    assert section["ai_insights"][0]["source"] == "gemini"
    assert section["ml_anomalies"][0]["metric"] == "response_time_ms"
    assert section["forecasts"][0]["value"] == 140
    assert section["host_telemetry"]["metrics"][0]["cpu_percent"] == 25
    assert response.json()["content"]["reporting_period"]["start"]


def test_all_site_report_includes_standalone_server_metrics(client):
    session = _register(client)
    agent_response = client.post(
        "/api/v1/agents",
        json={"name": "Standalone report server"},
        headers=_auth(session),
    )
    assert agent_response.status_code == 201
    db = SessionLocal()
    try:
        agent = db.get(MonitoringAgent, uuid.UUID(agent_response.json()["id"]))
        db.add(
            AgentMetric(
                agent_id=agent.id,
                website_id=None,
                recorded_at=datetime.now(UTC),
                cpu_percent=18,
                memory_percent=42,
                disk_percent=61,
                uptime_seconds=7200,
                network={},
                processes=[],
                logs=[],
            )
        )
        db.commit()
    finally:
        db.close()

    report = client.post("/api/v1/reports", json={}, headers=_auth(session))
    assert report.status_code == 200
    sections = report.json()["content"]["sections"]
    server = next(section for section in sections if section["kind"] == "server")
    assert server["website"] == "Standalone report server"
    assert server["url"] is None
    assert server["uptime_percent"] is None
    assert server["host_telemetry"]["metrics"][0]["cpu_percent"] == 18


# ---------------------------------------------------------------------------
# Agent management
# ---------------------------------------------------------------------------


def test_create_and_list_agent(client):
    session = _register(client)
    site = client.post(
        "/api/v1/websites",
        json={"name": "Agent site", "url": "https://agent-site.example.com"},
        headers=_auth(session),
    ).json()
    r = client.post(
        "/api/v1/agents",
        json={"name": "my-server", "website_id": site["id"]},
        headers=_auth(session),
    )
    assert r.status_code == 201
    body = r.json()
    assert "token" in body
    assert body["website_id"] == site["id"]
    listing = client.get("/api/v1/agents", headers=_auth(session)).json()
    assert any(item["name"] == "my-server" and item["website_id"] == site["id"] for item in listing)


def test_agent_cannot_be_linked_to_another_users_website(client):
    session = _register(client)
    other_user = _register(
        client,
        {"full_name": "User 2", "email": "agent-owner@example.com", "password": "supersecret"},
    )
    site = client.post(
        "/api/v1/websites",
        json={"name": "Private site", "url": "https://private-agent.example.com"},
        headers=_auth(other_user),
    ).json()
    response = client.post(
        "/api/v1/agents",
        json={"name": "not-my-agent", "website_id": site["id"]},
        headers=_auth(session),
    )
    assert response.status_code == 404


def test_linked_agent_ingest_creates_incident_for_its_website(client):
    session = _register(client)
    site = client.post(
        "/api/v1/websites",
        json={"name": "Telemetry site", "url": "https://telemetry.example.com"},
        headers=_auth(session),
    ).json()
    agent = client.post(
        "/api/v1/agents",
        json={"name": "host-agent", "website_id": site["id"]},
        headers=_auth(session),
    ).json()
    ingested = None
    for offset in range(3):
        ingested = client.post(
            "/api/v1/agents/ingest",
            json={
                "recorded_at": (datetime.now(UTC) - timedelta(seconds=20 * (2 - offset))).isoformat(),
                "cpu_percent": 99,
                "memory_percent": 20,
                "disk_percent": 30,
            },
            headers={"Authorization": f"Bearer {agent['token']}"},
        )

    incidents = client.get("/api/v1/incidents", headers=_auth(session)).json()
    assert ingested.status_code == 200
    assert len(incidents) == 1
    assert incidents[0]["website_id"] == site["id"]
    assert incidents[0]["category"] == "resource"


def test_agent_history_is_scoped_to_agent_and_returns_stored_metrics(client):
    session = _register(client)
    site = client.post(
        "/api/v1/websites",
        json={"name": "History site", "url": "https://agent-history.example.com"},
        headers=_auth(session),
    ).json()
    agent = client.post(
        "/api/v1/agents",
        json={"name": "history-host", "website_id": site["id"]},
        headers=_auth(session),
    ).json()
    ingested = client.post(
        "/api/v1/agents/ingest",
        json={
            "cpu_percent": 21.5,
            "memory_percent": 42,
            "disk_percent": 63,
            "network": {"bytes_sent": 1000, "bytes_recv": 2000},
        },
        headers={"Authorization": f"Bearer {agent['token']}"},
    )

    history = client.get(f"/api/v1/agents/{agent['id']}/metrics?hours=24", headers=_auth(session))

    assert ingested.status_code == 200
    assert history.status_code == 200
    body = history.json()
    assert body["agent"]["id"] == agent["id"]
    assert body["agent"]["website_id"] == site["id"]
    assert body["points"][-1]["cpu_percent"] == 21.5
    assert body["points"][-1]["memory_percent"] == 42
    assert body["points"][-1]["disk_percent"] == 63
    assert body["points"][-1]["network"]["bytes_recv"] == 2000


def test_agent_history_and_management_are_hidden_from_other_users(client):
    owner = _register(client)
    other_user = _register(
        client,
        {"full_name": "Other User", "email": "other-agent-user@example.com", "password": "supersecret"},
    )
    site = client.post(
        "/api/v1/websites",
        json={"name": "Private host", "url": "https://private-host.example.com"},
        headers=_auth(owner),
    ).json()
    agent = client.post(
        "/api/v1/agents",
        json={"name": "private-host", "website_id": site["id"]},
        headers=_auth(owner),
    ).json()

    assert client.get(f"/api/v1/agents/{agent['id']}/metrics", headers=_auth(other_user)).status_code == 404
    assert client.post(f"/api/v1/agents/{agent['id']}/rotate", headers=_auth(other_user)).status_code == 404
    assert client.post(f"/api/v1/agents/{agent['id']}/revoke", headers=_auth(other_user)).status_code == 404


def test_agents_on_one_website_keep_host_metrics_separate(client):
    session = _register(client)
    site = client.post(
        "/api/v1/websites",
        json={"name": "Multi-host site", "url": "https://multi-host.example.com"},
        headers=_auth(session),
    ).json()
    first = client.post("/api/v1/agents", json={"name": "host-east", "website_id": site["id"]}, headers=_auth(session)).json()
    second = client.post("/api/v1/agents", json={"name": "host-west", "website_id": site["id"]}, headers=_auth(session)).json()
    for agent, cpu in ((first, 18), (second, 76)):
        response = client.post(
            "/api/v1/agents/ingest",
            json={"cpu_percent": cpu, "memory_percent": cpu / 2, "disk_percent": cpu / 3},
            headers={"Authorization": f"Bearer {agent['token']}"},
        )
        assert response.status_code == 200

    first_history = client.get(f"/api/v1/agents/{first['id']}/metrics", headers=_auth(session)).json()
    second_history = client.get(f"/api/v1/agents/{second['id']}/metrics", headers=_auth(session)).json()
    assert first_history["points"][-1]["cpu_percent"] == 18
    assert second_history["points"][-1]["cpu_percent"] == 76
    assert first_history["agent"]["name"] == "host-east"
    assert second_history["agent"]["name"] == "host-west"


def test_agent_tokens_are_rejected_when_invalid_or_revoked(client):
    session = _register(client)
    agent = client.post("/api/v1/agents", json={"name": "token-host"}, headers=_auth(session)).json()
    payload = {"cpu_percent": 12, "memory_percent": 20, "disk_percent": 30}

    assert client.post("/api/v1/agents/ingest", json=payload).status_code == 401
    assert client.post("/api/v1/agents/ingest", json=payload, headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert client.post("/api/v1/agents/ingest", json=payload, headers={"Authorization": f"Bearer {agent['token']}"}).status_code == 200

    rotated = client.post(f"/api/v1/agents/{agent['id']}/rotate", headers=_auth(session)).json()
    assert client.post("/api/v1/agents/ingest", json=payload, headers={"Authorization": f"Bearer {agent['token']}"}).status_code == 401
    assert client.post("/api/v1/agents/ingest", json=payload, headers={"Authorization": f"Bearer {rotated['token']}"}).status_code == 200

    assert client.post(f"/api/v1/agents/{agent['id']}/revoke", headers=_auth(session)).status_code == 200
    assert client.post("/api/v1/agents/ingest", json=payload, headers={"Authorization": f"Bearer {rotated['token']}"}).status_code == 401


def test_agent_telemetry_rejects_out_of_range_and_unbounded_values(client):
    from pydantic import ValidationError

    from app.schemas.common import AgentMetricIn

    session = _register(client)
    agent = client.post("/api/v1/agents", json={"name": "validation-host"}, headers=_auth(session)).json()
    headers = {"Authorization": f"Bearer {agent['token']}"}

    assert client.post("/api/v1/agents/ingest", json={"cpu_percent": 101}, headers=headers).status_code == 422
    with pytest.raises(ValidationError):
        AgentMetricIn(cpu_percent=float("nan"))
    assert client.post("/api/v1/agents/ingest", json={"network": {"bytes_sent": -1}}, headers=headers).status_code == 422
    assert client.post("/api/v1/agents/ingest", json={"recorded_at": "2026-11-29T12:00:00"}, headers=headers).status_code == 422
    assert client.post("/api/v1/agents/ingest", json={"logs": ["x" * 501]}, headers=headers).status_code == 422


def test_agent_states_follow_server_heartbeat_timestamps(client):
    session = _register(client)
    created = client.post("/api/v1/agents", json={"name": "heartbeat-host"}, headers=_auth(session)).json()

    def agent_status() -> str:
        listing = client.get("/api/v1/agents", headers=_auth(session)).json()
        return next(item["status"] for item in listing if item["id"] == created["id"])

    assert agent_status() == "not-connected"
    accepted = client.post(
        "/api/v1/agents/ingest",
        json={"cpu_percent": 9},
        headers={"Authorization": f"Bearer {created['token']}"},
    )
    assert accepted.status_code == 200
    assert agent_status() == "connected"

    db = SessionLocal()
    try:
        agent = db.get(MonitoringAgent, uuid.UUID(created["id"]))
        agent.last_seen_at = datetime.now(UTC) - timedelta(seconds=180)
        db.commit()
    finally:
        db.close()
    assert agent_status() == "stale"

    db = SessionLocal()
    try:
        agent = db.get(MonitoringAgent, uuid.UUID(created["id"]))
        agent.last_seen_at = datetime.now(UTC) - timedelta(minutes=10)
        db.commit()
    finally:
        db.close()
    assert agent_status() == "offline"


def test_agent_metric_retention_removes_only_expired_samples(client):
    from app.core.config import get_settings
    from app.workers.tasks import purge_old_agent_metrics

    session = _register(client)
    created = client.post("/api/v1/agents", json={"name": "retention-host"}, headers=_auth(session)).json()
    old = AgentMetric(
        agent_id=uuid.UUID(created["id"]),
        recorded_at=datetime.now(UTC) - timedelta(days=get_settings().agent_metric_retention_days + 1),
        network={},
        processes=[],
        logs=[],
    )
    recent = AgentMetric(
        agent_id=uuid.UUID(created["id"]),
        recorded_at=datetime.now(UTC),
        network={},
        processes=[],
        logs=[],
    )
    db = SessionLocal()
    try:
        db.add_all([old, recent])
        db.commit()
        old_id, recent_id = old.id, recent.id
    finally:
        db.close()

    purge_old_agent_metrics()

    db = SessionLocal()
    try:
        assert db.get(AgentMetric, old_id) is None
        assert db.get(AgentMetric, recent_id) is not None
    finally:
        db.close()


def test_downloaded_agent_collects_local_host_and_completes_telemetry_workflow(client):
    from app.monitoring_agent import collect_snapshot

    session = _register(client)
    site = client.post(
        "/api/v1/websites",
        json={"name": "Local host site", "url": "https://local-agent.example.com"},
        headers=_auth(session),
    ).json()
    agent = client.post(
        "/api/v1/agents",
        json={"name": "authorized-local-host", "website_id": site["id"]},
        headers=_auth(session),
    ).json()
    snapshot = collect_snapshot()
    downloaded = client.get("/api/v1/agents/download")
    ingested = client.post(
        "/api/v1/agents/ingest",
        json=snapshot,
        headers={"Authorization": f"Bearer {agent['token']}"},
    )
    history = client.get(f"/api/v1/agents/{agent['id']}/metrics", headers=_auth(session)).json()
    listing = client.get("/api/v1/agents", headers=_auth(session)).json()
    listed_agent = next(item for item in listing if item["id"] == agent["id"])

    assert downloaded.status_code == 200
    assert "attachment" in downloaded.headers["content-disposition"]
    assert "ROOTLENS_API_URL" in downloaded.text
    assert ingested.status_code == 200
    assert history["agent"]["website_id"] == site["id"]
    assert len(history["points"]) == 1
    assert history["points"][0]["uptime_seconds"] >= 0
    assert 0 <= history["points"][0]["cpu_percent"] <= 100
    assert listed_agent["status"] == "connected"
    assert listed_agent["network"]["bytes_recv"] >= 0


def test_revoke_agent(client):
    session = _register(client)
    created = client.post("/api/v1/agents", json={"name": "srv"}, headers=_auth(session)).json()
    r = client.post(f"/api/v1/agents/{created['id']}/revoke", headers=_auth(session))
    assert r.status_code == 200
    listing = client.get("/api/v1/agents", headers=_auth(session)).json()
    agent = next(item for item in listing if item["id"] == created["id"])
    assert agent["revoked"] is True


# ---------------------------------------------------------------------------
# Health
# ---------------------------------------------------------------------------


def test_health_endpoint(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_health_live(client):
    r = client.get("/health/live")
    assert r.status_code == 200
    assert r.json()["status"] == "live"


def test_notification_queue_uses_the_incidents_owned_website_and_saved_rca(client, monkeypatch):
    session = _register(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == session["user"]["email"]).one()
        target = Website(
            user_id=user.id,
            name="Storefront & Checkout",
            url="https://store.example.test",
            hostname="store.example.test",
        )
        unrelated = Website(
            user_id=user.id,
            name="Unrelated internal site",
            url="https://internal.example.test",
            hostname="internal.example.test",
        )
        db.add_all([target, unrelated])
        db.flush()
        incident = Incident(
            website_id=target.id,
            user_id=user.id,
            public_id="INC-EMAIL01",
            title="Response time regression",
            category="latency",
            severity="high",
            status="open",
            fingerprint="latency-email-test",
            detected_at=datetime.now(UTC),
            symptoms=["Response time exceeded the saved threshold."],
            evidence={
                "response_time_ms": 3200,
                "baseline_ms": 500,
                "threshold_ms": 2000,
                "deviation_ms": 2700,
            },
        )
        db.add(incident)
        db.flush()
        db.add(
            RcaAnalysis(
                incident_id=incident.id,
                observed_problem="Response time exceeded the saved threshold.",
                hypotheses=[{"title": "An upstream service may be slow", "confidence": "low"}],
                verification_steps=["Inspect the upstream service timing."],
                recommended_actions=["Check the upstream dependency health."],
                preventive_measures=["Alert on upstream latency changes."],
            )
        )
        db.add(
            AiRecommendation(
                website_id=target.id,
                incident_id=incident.id,
                user_id=user.id,
                source="fallback",
                kind="incident",
                content={
                    "likely_causes": ["An upstream service may be slow"],
                    "troubleshooting_steps": ["Compare dependency timing with the prior baseline."],
                    "preventive_actions": ["Add an upstream latency alert."],
                    "confidence_note": "Low confidence; validate with monitoring evidence.",
                },
                is_simulated=False,
            )
        )
        db.flush()
        monkeypatch.setattr(get_settings(), "public_app_url", "https://app.example.test")

        from app.services.notifications import queue_notification

        delivery = queue_notification(
            db,
            user=user,
            event_key="test:owned-incident",
            event_type="incident",
            subject="RootLens: response regression",
            body="Existing caller summary.",
            incident_id=incident.id,
            website_id=target.id,
        )
        assert delivery is not None
        assert "Storefront & Checkout" in delivery.subject
        assert "INC-EMAIL01" in delivery.body
        assert "Response time exceeded the saved threshold." in delivery.body
        assert "Unrelated internal site" not in delivery.body
        assert "internal.example.test" not in delivery.html_body
        assert "https://app.example.test/incidents/" in delivery.html_body
        assert "upstream latency alert" in delivery.body
        assert "Low confidence; validate with monitoring evidence." in delivery.body

        other_session = _register(
            client,
            {"full_name": "Other User", "email": "other@example.com", "password": "other-secret"},
        )
        other_user = db.query(User).filter(User.email == other_session["user"]["email"]).one()
        with pytest.raises(ValueError, match="unavailable for this account"):
            queue_notification(
                db,
                user=other_user,
                event_key="test:cross-account",
                event_type="incident",
                subject="Must not leak",
                body="",
                incident_id=incident.id,
            )
        assert db.query(NotificationDelivery).filter_by(event_key="test:cross-account").count() == 0
    finally:
        db.close()


def test_standalone_agent_notifications_include_recovery_duration_and_saved_metrics(client, monkeypatch):
    session = _register(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == session["user"]["email"]).one()
        now = datetime.now(UTC)
        agent = MonitoringAgent(
            user_id=user.id,
            name="Build host 01",
            token_hash=uuid.uuid4().hex * 2,
            last_seen_at=now,
            offline_since=now - timedelta(minutes=10),
        )
        db.add(agent)
        db.flush()
        db.add_all(
            [
                AgentMetric(
                    agent_id=agent.id,
                    website_id=None,
                    recorded_at=now - timedelta(minutes=9),
                    cpu_percent=96,
                    memory_percent=71,
                    disk_percent=45,
                ),
                AgentMetric(
                    agent_id=agent.id,
                    website_id=None,
                    recorded_at=now,
                    cpu_percent=22,
                    memory_percent=69,
                    disk_percent=44,
                ),
            ]
        )
        monkeypatch.setattr(get_settings(), "public_app_url", "https://app.example.test")

        from app.services.notifications import queue_notification

        offline = queue_notification(
            db,
            user=user,
            event_key="standalone:offline",
            event_type="agent_disconnection",
            subject="Agent disconnected",
            body="Standalone agent stopped sending telemetry.",
            agent_id=agent.id,
            occurred_at=agent.offline_since,
            status_override="Open",
            severity_override="high",
            category_override="agent_offline",
            extra_evidence={"offline_threshold_seconds": 300},
        )
        recovery = queue_notification(
            db,
            user=user,
            event_key="standalone:recovered",
            event_type="recovery",
            subject="Agent recovered",
            body="Standalone agent resumed telemetry.",
            agent_id=agent.id,
            occurred_at=now,
            status_override="Resolved",
            severity_override="high",
            category_override="agent_offline",
            extra_evidence={"recovery_duration_seconds": 600},
        )

        assert offline is not None and recovery is not None
        assert "Build host 01" in offline.subject
        assert "Build host 01" in offline.html_body
        assert "Not linked" in offline.body
        assert "Incident ID: Not assigned to this alert" in recovery.body
        assert "Observed incident duration: 600.00 seconds" in recovery.body
        assert "96.00%" in recovery.html_body and "22.00%" in recovery.html_body
        assert "https://app.example.test/dashboard" in recovery.body
        assert "https://app.example.test/reports" in recovery.body
    finally:
        db.close()


def test_standalone_agent_offline_detector_queues_one_open_and_one_recovery(client, monkeypatch):
    session = _register(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == session["user"]["email"]).one()
        agent = MonitoringAgent(
            user_id=user.id,
            name="Standalone node",
            token_hash=uuid.uuid4().hex * 2,
            last_seen_at=datetime.now(UTC) - timedelta(minutes=8),
        )
        db.add(agent)
        db.commit()
        agent_id = agent.id
        monkeypatch.setattr(get_settings(), "public_app_url", "https://app.example.test")
    finally:
        db.close()

    from app.workers.tasks import detect_agent_offline

    opened = detect_agent_offline.run()
    assert opened["opened"] == 1
    db = SessionLocal()
    try:
        agent = db.get(MonitoringAgent, agent_id)
        assert agent is not None and agent.offline_since is not None
        deliveries = db.query(NotificationDelivery).filter_by(agent_id=agent_id).all()
        assert len(deliveries) == 1
        assert deliveries[0].event_type == "agent_disconnection"
        assert "Standalone node" in deliveries[0].subject
        assert "Incident ID: Not assigned to this alert" in deliveries[0].body
        agent.last_seen_at = datetime.now(UTC)
        db.commit()
    finally:
        db.close()

    recovered = detect_agent_offline.run()
    assert recovered["recovered"] == 1
    db = SessionLocal()
    try:
        agent = db.get(MonitoringAgent, agent_id)
        assert agent is not None and agent.offline_since is None
        deliveries = db.query(NotificationDelivery).filter_by(agent_id=agent_id).all()
        assert sorted(row.event_type for row in deliveries) == ["agent_disconnection", "recovery"]
        recovery_delivery = next(row for row in deliveries if row.event_type == "recovery")
        assert "Observed incident duration:" in recovery_delivery.body
        assert db.query(Incident).count() == 0
    finally:
        db.close()


def test_anomaly_notification_is_non_causal_and_deduplicated(client, monkeypatch):
    session = _register(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == session["user"]["email"]).one()
        website = Website(
            user_id=user.id,
            name="Metrics site",
            url="https://metrics.example.test",
            hostname="metrics.example.test",
        )
        db.add(website)
        db.flush()
        monkeypatch.setattr(get_settings(), "public_app_url", "https://app.example.test")

        from app.services.notifications import queue_notification

        parameters = {
            "user": user,
            "event_key": "anomaly:metrics-site:cpu:window-1",
            "event_type": "anomaly",
            "subject": "Unusual CPU pattern",
            "body": "A statistical anomaly was recorded.",
            "website_id": website.id,
            "occurred_at": datetime.now(UTC),
            "category_override": "anomaly",
            "extra_evidence": {
                "metric": "cpu_percent",
                "method": "robust_z_score",
                "value": 97.0,
                "baseline": 51.0,
                "score": 4.2,
            },
        }
        delivery = queue_notification(db, **parameters)
        duplicate = queue_notification(db, **parameters)

        assert delivery is not None
        assert duplicate is None
        assert "Metrics site" in delivery.subject
        assert "Not assigned to this alert" in delivery.body
        assert "Statistical signal only; not an incident" in delivery.body
        assert "not a confirmed incident or root cause" in delivery.body
        assert "Recorded statistical evidence (not causal proof)" in delivery.html_body
        assert "97.00%" in delivery.body
    finally:
        db.close()


def test_saved_ml_anomalies_enqueue_cooldown_deduplicated_notifications(client, monkeypatch):
    session = _register(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == session["user"]["email"]).one()
        website = Website(
            user_id=user.id,
            name="Telemetry site",
            url="https://telemetry.example.test",
            hostname="telemetry.example.test",
        )
        db.add(website)
        db.flush()
        now = datetime.now(UTC)
        job = ScanJob(
            website_id=website.id,
            user_id=user.id,
            trigger="scheduled",
            status="succeeded",
            started_at=now,
            finished_at=now,
        )
        agent = MonitoringAgent(
            user_id=user.id,
            website_id=website.id,
            name="Telemetry node A",
            token_hash=uuid.uuid4().hex * 2,
            last_seen_at=now,
        )
        db.add_all([job, agent])
        db.flush()
        db.add_all(
            [
                AgentMetric(
                    agent_id=agent.id,
                    website_id=website.id,
                    recorded_at=now - timedelta(minutes=2),
                    cpu_percent=40,
                    memory_percent=50,
                    disk_percent=45,
                ),
                AgentMetric(
                    agent_id=agent.id,
                    website_id=website.id,
                    recorded_at=now,
                    cpu_percent=97,
                    memory_percent=52,
                    disk_percent=46,
                ),
                AvailabilityMeasurement(
                    scan_job_id=job.id,
                    website_id=website.id,
                    checked_at=now - timedelta(minutes=1),
                    is_up=True,
                    confirmed_failure=False,
                    http_status=200,
                    response_time_ms=350,
                    dns_ok=True,
                    redirect_count=0,
                    is_simulated=False,
                ),
                AvailabilityMeasurement(
                    scan_job_id=job.id,
                    website_id=website.id,
                    checked_at=now,
                    is_up=True,
                    confirmed_failure=False,
                    http_status=200,
                    response_time_ms=900,
                    dns_ok=True,
                    redirect_count=0,
                    is_simulated=False,
                ),
            ]
        )
        db.flush()
        monkeypatch.setattr(get_settings(), "public_app_url", "https://app.example.test")

        from app.services import monitoring
        from app.services.detection.anomaly import AnomalyResult

        def anomaly(values, metric, _model_blob):
            return (
                AnomalyResult(
                    metric=metric,
                    record_type="anomaly",
                    method="test_statistical_signal",
                    model_trained=False,
                    score=4.2,
                    is_anomaly=True,
                    value=float(values[-1]),
                    baseline=float(values[0]),
                    evidence={"sample_count": len(values)},
                ),
                None,
            )

        monkeypatch.setattr(monitoring, "evaluate_series", anomaly)
        monkeypatch.setattr(monitoring, "forecast_trend", lambda _values, _metric: None)
        monitoring._store_anomalies(db, website, job)

        deliveries = db.query(NotificationDelivery).filter_by(event_type="anomaly").all()
        assert len(deliveries) == 4
        agent_notifications = [row for row in deliveries if row.agent_id == agent.id]
        assert len(agent_notifications) == 3
        assert all("Telemetry node A" in row.subject for row in agent_notifications)
        assert all("not a confirmed incident or root cause" in row.body for row in deliveries)
        assert all(row.html_body for row in deliveries)
    finally:
        db.close()


def test_cloud_cron_authentication_timestamp_and_replay_protection(client, monkeypatch):
    settings = get_settings()
    secret = "test-cloud-cron-secret-" + ("x" * 24)
    monkeypatch.setattr(settings, "scheduled_execution_mode", "cloud")
    monkeypatch.setattr(settings, "cloud_cron_hmac_secret", secret)
    calls = []

    import app.api.cloud as cloud_api

    monkeypatch.setattr(cloud_api, "run_cloud_execution", lambda _db, token: calls.append(token) or {"ran": True})
    headers = _cloud_headers(secret)

    response = client.post("/internal/cron", headers=headers)
    assert response.status_code == 200
    assert response.json()["ran"] is True
    assert len(calls) == 1
    assert client.post("/internal/cron", headers=headers).status_code == 409

    expired = _cloud_headers(secret, timestamp=int(datetime.now(UTC).timestamp()) - 301)
    assert client.post("/internal/cron", headers=expired).status_code == 401
    tampered = _cloud_headers(secret)
    tampered["X-RootLens-Signature"] = "0" * 64
    assert client.post("/internal/cron", headers=tampered).status_code == 401
    assert len(calls) == 1


def test_cloud_execution_lease_rejects_overlap_and_recovers_expiry(client):
    from app.services.cloud_execution import acquire_cloud_lease, release_cloud_lease

    now = datetime.now(UTC)
    db = SessionLocal()
    try:
        first = acquire_cloud_lease(db, now=now)
        assert first
        assert acquire_cloud_lease(db, now=now) is None
        assert acquire_cloud_lease(db, now=now + timedelta(seconds=901))
        release_cloud_lease(db, first)
    finally:
        db.close()


def test_postgres_advisory_lock_holds_transaction_until_release(monkeypatch):
    from types import SimpleNamespace

    import app.services.cloud_execution as cloud_execution

    class FakeConnection:
        def __init__(self, acquired):
            self.acquired = acquired
            self.rolled_back = False
            self.closed = False

        def scalar(self, statement, params):
            assert "pg_try_advisory_xact_lock" in str(statement)
            assert params["lock_key"]
            return self.acquired

        def rollback(self):
            self.rolled_back = True

        def close(self):
            self.closed = True

    class FakeEngine:
        dialect = SimpleNamespace(name="postgresql")

        def __init__(self, connection):
            self.connection = connection

        def connect(self):
            return self.connection

    acquired_connection = FakeConnection(True)
    monkeypatch.setattr(cloud_execution, "engine", FakeEngine(acquired_connection))
    connection, acquired = cloud_execution.try_acquire_cloud_advisory_lock()
    assert acquired and connection is acquired_connection
    assert not acquired_connection.rolled_back and not acquired_connection.closed

    cloud_execution.release_cloud_advisory_lock(connection)
    assert acquired_connection.rolled_back and acquired_connection.closed

    busy_connection = FakeConnection(False)
    monkeypatch.setattr(cloud_execution, "engine", FakeEngine(busy_connection))
    connection, acquired = cloud_execution.try_acquire_cloud_advisory_lock()
    assert not acquired and connection is None
    assert busy_connection.rolled_back and busy_connection.closed


def test_cloud_manual_scan_is_durable_and_retries_after_failure(client, monkeypatch):
    session = _register(client)
    monkeypatch.setattr(get_settings(), "scheduled_execution_mode", "cloud")
    monkeypatch.setattr("app.api.websites.enqueue_scan", lambda _website_id: pytest.fail("Cloud mode must not enqueue Celery"))
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == session["user"]["email"]).one()
        website = Website(
            user_id=user.id,
            name="Cloud scan site",
            url="https://cloud-scan.example.test",
            hostname="cloud-scan.example.test",
        )
        db.add(website)
        db.commit()
        website_id = website.id
    finally:
        db.close()

    response = client.post(f"/api/v1/websites/{website_id}/scans", headers=_auth(session))
    assert response.status_code == 200
    assert response.json()["execution"] == "queued"
    scan_id = uuid.UUID(response.json()["scan_id"])
    duplicate = client.post(f"/api/v1/websites/{website_id}/scans", headers=_auth(session))
    assert duplicate.status_code == 200
    assert duplicate.json()["scan_id"] == str(scan_id)

    from app.services import manual_scans

    attempts = []

    def fail_then_succeed(db, _website, trigger, *, job=None):
        assert trigger == "manual"
        attempts.append(job.id)
        if len(attempts) == 1:
            raise RuntimeError("temporary scan failure")
        job.status = "succeeded"
        job.finished_at = datetime.now(UTC)
        db.commit()
        return job

    monkeypatch.setattr(manual_scans, "run_scan", fail_then_succeed)
    db = SessionLocal()
    try:
        failed = manual_scans.process_manual_scans(db, limit=1, lease_seconds=120, max_attempts=3)
        assert failed["retried"] == 1
        job = db.get(ScanJob, scan_id)
        assert job is not None and job.status == "queued" and job.attempt_count == 1
        job.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()

        recovered = manual_scans.process_manual_scans(db, limit=1, lease_seconds=120, max_attempts=3)
        assert recovered["succeeded"] == 1
        job = db.get(ScanJob, scan_id)
        assert job is not None and job.status == "succeeded" and job.attempt_count == 2
        assert job.lease_token is None
    finally:
        db.close()


def test_notification_claim_is_deduplicated_and_retryable(client, monkeypatch):
    session = _register(client)
    db = SessionLocal()
    try:
        user = db.query(User).filter(User.email == session["user"]["email"]).one()
        from app.services.notifications import queue_notification

        params = {
            "user": user,
            "event_key": "cloud-cron-notification:one",
            "event_type": "anomaly",
            "subject": "Test notification",
            "body": "Test body",
            "category_override": "anomaly",
        }
        delivery = queue_notification(db, **params)
        assert delivery is not None
        assert queue_notification(db, **params) is None
        delivery_id = delivery.id
        db.commit()
    finally:
        db.close()

    from app.services import notification_queue

    sends = []

    def fail_once(*_args):
        sends.append(1)
        if len(sends) == 1:
            raise RuntimeError("temporary email failure")

    monkeypatch.setattr(notification_queue, "send_notification", fail_once)
    db = SessionLocal()
    try:
        row = db.get(NotificationDelivery, delivery_id)
        assert row is not None
        row.status = "sending"
        row.locked_until = datetime.now(UTC) + timedelta(seconds=120)
        row.lease_token = "already-claimed"
        db.commit()
        skipped = notification_queue.process_notification_queue(db, limit=5, lease_seconds=120)
        assert skipped["processed"] == 0
        assert sends == []

        row = db.get(NotificationDelivery, delivery_id)
        assert row is not None
        row.status = "pending"
        row.locked_until = None
        row.lease_token = None
        row.attempt_count = 0
        db.commit()
        failed = notification_queue.process_notification_queue(db, limit=5, lease_seconds=120)
        assert failed == {"processed": 1, "delivered": 0, "failed": 1}
        row = db.get(NotificationDelivery, delivery_id)
        assert row is not None and row.status == "retry" and row.lease_token is None
        row.next_attempt_at = datetime.now(UTC) - timedelta(seconds=1)
        db.commit()

        recovered = notification_queue.process_notification_queue(db, limit=5, lease_seconds=120)
        assert recovered == {"processed": 1, "delivered": 1, "failed": 0}
        row = db.get(NotificationDelivery, delivery_id)
        assert row is not None and row.status == "delivered" and row.attempt_count == 2
        assert row.lease_token is None

        duplicate = notification_queue.process_notification_queue(db, limit=5, lease_seconds=120)
        assert duplicate["processed"] == 0
        assert len(sends) == 2
    finally:
        db.close()
