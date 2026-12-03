# 🔍 RootLens

### AI-Assisted Website and Infrastructure Monitoring with Incident Detection, Root Cause Analysis and Predictive Analytics

**Monitor smarter. Detect earlier. Understand failures. Resolve faster.**









\


---

## Overview

RootLens is a full-stack, AI-assisted website and infrastructure monitoring platform designed to detect operational problems, analyze incidents, identify possible root causes, forecast performance trends and provide actionable recommendations.

Unlike traditional uptime monitoring systems that primarily indicate whether a website is available, RootLens combines external website monitoring, authorized internal server telemetry, incident management, machine learning and generative AI within a unified platform.

The system uses real monitoring measurements and historical observations to help developers, website owners and IT teams understand system health and make informed troubleshooting decisions.

## Problem Statement

Modern websites and applications depend on multiple interconnected services. Performance degradation, server resource exhaustion, network failures and configuration problems can negatively affect availability and user experience.

Traditional monitoring tools may provide alerts without sufficient explanations or actionable recommendations. Developers often need to investigate multiple systems manually to identify possible causes.

RootLens addresses this problem by integrating monitoring, incident detection, evidence-based analysis, AI-assisted recommendations, predictive analytics and reporting into a single platform.

## Objectives

- Monitor website availability and performance using real measurements.
- Collect internal infrastructure metrics through authorized monitoring agents.
- Automatically detect incidents and abnormal system behavior.
- Classify incidents according to severity.
- Provide evidence-based root cause analysis.
- Generate AI-assisted troubleshooting recommendations.
- Analyze historical performance using statistical and machine learning techniques.
- Forecast future resource and response-time trends.
- Deliver informative email notifications.
- Generate professional, human-readable monitoring reports.
- Maintain secure, account-specific access to monitoring information.

---

## Key Features

### 1. Website Monitoring

RootLens performs real website checks and stores observations for historical analysis.

- HTTP availability and status monitoring.
- Website response-time measurement.
- Connection failure and timeout detection.
- DNS resolution checks.
- SSL/TLS certificate inspection.
- Security-header analysis.
- Basic SEO and accessibility-related observations.
- Optional Google PageSpeed Insights integration.
- Manual and scheduled monitoring.
- Website-specific historical records.

### 2. Infrastructure and Server Monitoring

RootLens supports authorized internal monitoring through a lightweight Python monitoring agent.

The agent collects:

- CPU utilization.
- RAM utilization.
- Disk utilization.
- Network activity.
- System uptime.
- Agent heartbeat and connectivity status.

Users can register individual agents, securely generate access tokens, download the monitoring agent and install it on authorized computers or servers.

Agents may be associated with monitored websites or operate independently.

The platform supports historical resource visualization, sustained resource incident detection, offline detection, recovery tracking and resource forecasting.

**Important:** Public website monitoring cannot directly reveal internal server resource usage. Internal metrics require an authorized monitoring agent.

### 3. Intelligent Incident Management

RootLens converts abnormal monitoring observations into structured incident records.

- Automatic incident detection.
- Severity classification.
- Incident identification and timestamps.
- Website-specific and infrastructure-specific incidents.
- Open, acknowledged and resolved states.
- Incident history and recovery tracking.
- Duplicate incident prevention and cooldown mechanisms.
- Links to RCA and AI-generated insights.

### 4. Root Cause Analysis

The RCA module analyzes available monitoring evidence to identify possible explanations for detected incidents.

Analysis may include:

- Observed HTTP errors.
- Connection failures.
- Response-time degradation.
- DNS and SSL/TLS observations.
- Internal resource utilization.
- Historical performance measurements.
- Supporting evidence.
- Possible causes.
- Confidence information where available.
- Recommended investigation steps.

RootLens distinguishes confirmed observations from suspected root causes.

An external website timeout, for example, does not automatically establish that the internal server CPU is overloaded.

### 5. Google Gemini AI Integration

RootLens integrates Google Gemini to generate understandable incident explanations and troubleshooting recommendations.

AI-assisted analysis may provide:

- Incident summaries.
- Explanations of detected symptoms.
- Possible underlying causes.
- Potential operational impact.
- Corrective actions.
- Preventive recommendations.

A rule-based fallback is available when the external AI service cannot be accessed.

Existing analysis can be reused to reduce unnecessary API requests.

AI-generated explanations are investigative guidance rather than guaranteed diagnoses.

### 6. Machine Learning and Predictive Analytics

RootLens analyzes historical monitoring measurements to identify abnormal behavior and estimate future performance trends.

Implemented techniques include:

- Statistical anomaly detection.
- Isolation Forest anomaly detection.
- Linear response-time forecasting.
- Historical performance analysis.
- Resource anomaly detection and forecasting.
- Actual versus predicted performance visualization.
- Model readiness and sample-count indicators.

The existing website response-time forecasting workflow requires at least 20 valid real measurements.

Predictions represent estimated trends based on historical observations. They do not guarantee that a future outage will occur.

### 7. Professional Email Notifications

RootLens supports transactional email notifications using Brevo or SMTP.

Notification capabilities include:

- Website availability alerts.
- Website performance degradation alerts.
- Infrastructure resource alerts.
- Agent offline notifications.
- Anomaly notifications.
- Incident recovery notifications.

Branded HTML emails include available information such as:

- RootLens logo and product identity.
- Affected website name and URL.
- Server or monitoring agent name.
- Incident identification.
- Severity and status.
- Detection timestamp.
- Current metrics and historical baselines.
- Confirmed evidence.
- Available RCA findings and AI recommendations.
- Recovery details.
- Links to relevant authenticated application pages.
- Notification preferences and support information.

The notification system includes plain-text fallback, persisted delivery records, retry handling, cooldowns and deduplication.

### 8. Professional Reports and Data Export

RootLens generates structured reports using saved monitoring information.

Reports may contain:

- Executive summaries.
- Website or server identification.
- Reporting period.
- Availability observations.
- Response-time statistics.
- Performance charts.
- DNS and SSL/TLS information.
- Available PageSpeed results.
- Incident history.
- Root cause analysis.
- AI recommendations.
- Machine learning anomalies and forecasts.
- Infrastructure telemetry.

Supported export formats:

| Format | Purpose                                   |
| ------ | ----------------------------------------- |
| PDF    | Professional, branded A4 reports          |
| CSV    | Spreadsheet and tabular data analysis     |
| JSON   | Technical integration and structured data |

Reports provide a human-readable preview before downloading.

Exports use existing saved report snapshots without triggering unnecessary monitoring, Gemini or PageSpeed API requests.

Missing measurements are not fabricated.

### 9. Unified Dashboard

RootLens provides a responsive interface for accessing monitoring information and managing incidents.

Dashboard capabilities include:

- Website health overview.
- Website management.
- Incident management.
- Server monitoring.
- Root cause analysis.
- AI insights.
- Machine learning analytics.
- Reports and exports.
- Account and notification settings.
- Light, dark and system themes.
- Customizable interface accents.
- Responsive navigation and consistent branding.

---

## Technology Stack

| Category                  | Technology                |
| ------------------------- | ------------------------- |
| Frontend                  | Next.js                   |
| Frontend language         | TypeScript                |
| Styling                   | Tailwind CSS              |
| Data visualization        | Recharts                  |
| Backend                   | FastAPI                   |
| Backend language          | Python                    |
| ORM                       | SQLAlchemy                |
| Data validation           | Pydantic                  |
| Database                  | PostgreSQL                |
| Managed database          | Supabase                  |
| Message broker            | Redis                     |
| Managed Redis             | Upstash                   |
| Background processing     | Celery                    |
| Task scheduling           | Celery Beat               |
| Optional scheduled mode   | Cloudflare Cron + Render  |
| Machine learning          | scikit-learn              |
| Generative AI             | Google Gemini             |
| Website performance       | Google PageSpeed Insights |
| Infrastructure monitoring | Python monitoring agent   |
| System metrics            | psutil                    |
| Email notifications       | Brevo / SMTP              |
| PDF generation            | ReportLab                 |
| Database migrations       | Alembic                   |
| Authentication            | JWT-based authentication  |
| Version control           | Git and GitHub            |
| Frontend hosting target   | Vercel                    |
| Backend hosting target    | Render                    |

---

### Architecture Components

**Frontend:** Provides the user interface, authentication screens, monitoring dashboards, charts, incident workflows and report previews.

**Backend:** Handles API requests, monitoring operations, authentication, incident management and integration with external services.

**Database:** Stores user accounts, monitored websites, agent records, telemetry, incidents, RCA results, predictions, reports and notification delivery information.

**Redis:** Coordinates background task communication and result handling.

**Celery Worker:** Executes monitoring, analysis and notification tasks asynchronously.

**Celery Beat:** Schedules periodic monitoring and maintenance tasks.

**Cloud scheduler (optional):** A Cloudflare Worker signs a five-minute request to the Render API. The API claims bounded PostgreSQL work directly without a persistent Celery process.

**Monitoring Agent:** Collects authorized host-level resource measurements and submits telemetry to the backend.

**Machine Learning:** Analyzes historical measurements and generates anomalies and forecasts when sufficient data exists.

**Google Gemini:** Provides AI-assisted incident explanations and recommendations.

**Brevo:** Delivers transactional email notifications through an HTTPS API.

---

## System Workflow

1. The user registers or logs into RootLens.
2. The user adds a website or registers a monitoring agent.
3. RootLens performs manual or scheduled monitoring.
4. Real observations are stored in PostgreSQL.
5. Monitoring evidence is evaluated for abnormal behavior.
6. Detected problems generate or update incident records.
7. RCA evaluates available evidence and possible causes.
8. Gemini provides AI-assisted explanations when configured.
9. Machine learning analyzes historical trends.
10. Notifications are queued according to user preferences.
11. Users investigate incidents through the dashboard.
12. Monitoring reports can be generated and exported.

---

## Project Structure

```text
incident-rca/
│
├── agent/
│   ├── monitoring_agent.py
│   ├── requirements.txt
│   └── README.md
│
├── backend/
│   ├── app/
│   │   ├── api/
│   │   ├── core/
│   │   ├── models/
│   │   ├── schemas/
│   │   ├── services/
│   │   ├── workers/
│   │   ├── monitoring_agent.py
│   │   └── main.py
│   ├── alembic/
│   ├── tests/
│   ├── check_connections.py
│   ├── requirements.txt
│   ├── alembic.ini
│   ├── Dockerfile
│   └── .env.example
│
├── frontend/
│   ├── app/
│   ├── components/
│   ├── lib/
│   ├── public/
│   ├── package.json
│   ├── package-lock.json
│   ├── next.config.ts
│   ├── Dockerfile
│   ├── vercel.json
│   └── .env.example
│
├── deploy/
│   ├── docker-compose.yml
│   ├── railway.json
│   └── render.yaml
│
├── docs/
│   ├── SETUP_SERVICES.md
│   └── IMPLEMENTATION_REPORT.md
│
├── .env.example
├── .gitignore
└── README.md
```

---

## Getting Started

### Prerequisites

- Python 3.x.
- Node.js and npm.
- Git.
- PostgreSQL database.
- Redis-compatible service.
- Google Gemini API key for optional AI integration.
- Google PageSpeed API key for optional performance analysis.
- Brevo API key or SMTP configuration for email notifications.

Supabase and Upstash can be used as managed PostgreSQL and Redis services.

### 1. Clone the Repository

```bash
git clone https://github.com/Omchandrakar0817/Root-lens.git
cd Root-lens
```

### 2. Create a Python Virtual Environment

Windows CMD:

```cmd
python -m venv .venv
.venv\Scripts\activate.bat
```

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Linux or macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
```

### 3. Install Backend Dependencies

```bash
cd backend
python -m pip install -r requirements.txt
```

### 4. Configure Environment Variables

Create `backend/.env` using `backend/.env.example` as a template.

Create `frontend/.env.local` using `frontend/.env.example` as a template.

Configure the required service credentials.

#### Backend Configuration

| Variable                    | Purpose                       |
| --------------------------- | ----------------------------- |
| DATABASE_URL                | PostgreSQL connection         |
| REDIS_URL                   | Redis connection              |
| CELERY_BROKER_URL           | Background task broker        |
| CELERY_RESULT_BACKEND       | Task result backend           |
| JWT_SECRET                  | Authentication signing secret |
| JWT_REFRESH_SECRET          | Refresh token signing secret  |
| CORS_ORIGINS                | Authorized frontend origins   |
| EMAIL_PROVIDER              | Email delivery provider       |
| BREVO_API_KEY               | Brevo authentication          |
| BREVO_SENDER_EMAIL          | Verified sender address       |
| BREVO_SENDER_NAME           | Email sender display name     |
| PUBLIC_APP_URL              | Frontend URL for email links  |
| NOTIFICATION_REPLY_TO       | Optional reply address        |
| SUPPORT_EMAIL               | Optional support address      |
| AGENT_METRIC_RETENTION_DAYS | Agent telemetry retention     |

Configure Gemini and PageSpeed credentials using the exact variable names provided in the repository's environment templates.

Never commit actual credentials or environment files.

#### Frontend Configuration

```env
NEXT_PUBLIC_API_URL=http://localhost:8000/api/v1
```

#### Brevo Configuration

```env
EMAIL_PROVIDER=brevo
BREVO_API_KEY=your-brevo-api-key
BREVO_SENDER_EMAIL=verified-sender@example.com
BREVO_SENDER_NAME=RootLens

PUBLIC_APP_URL=http://localhost:3000

NOTIFICATION_REPLY_TO=support@example.com
SUPPORT_EMAIL=support@example.com
```

Replace example values with valid configuration.

The sender must be verified in Brevo. If IP restrictions are enabled, authorize the outbound IP addresses of the services sending email.

For production, use the deployed frontend HTTPS URL in `PUBLIC_APP_URL`.

#### Alternative SMTP Configuration

```env
EMAIL_PROVIDER=smtp
SMTP_HOST=smtp.example.com
SMTP_PORT=587
SMTP_USERNAME=your-username
SMTP_PASSWORD=your-password
SMTP_FROM=RootLens <verified-sender@example.com>
SMTP_USE_TLS=true
```

### 5. Verify Connections

From the backend directory:

```bash
python -m pip check
python check_connections.py
```

### 6. Apply Database Migrations

```bash
python -m alembic upgrade head
python -m alembic current
python -m alembic heads
```

The latest reported migration is `20261203_0004`.

Review migrations and verify the target database before applying production schema changes.

### 7. Start the Backend

```bash
python -m uvicorn app.main:app --reload --port 8000
```

Backend URL:

[http://localhost:8000](http://localhost:8000)

Interactive API documentation:

[http://localhost:8000/docs](http://localhost:8000/docs)

### 8. Start Celery Worker

Open another terminal, activate the virtual environment and enter the backend directory.

```bash
python -m celery -A app.workers.celery_app worker --loglevel=info --pool=solo
```

### 9. Start Celery Beat

Open another terminal, activate the virtual environment and enter the backend directory.

```bash
python -m celery -A app.workers.celery_app beat --loglevel=info
```

Only one scheduler should be active for the same monitoring workload.

### 10. Start the Frontend

From the repository root:

```bash
cd frontend
npm ci
npm run dev
```

Open RootLens:

[http://localhost:3000](http://localhost:3000)

---

## How to Use RootLens

### Website Monitoring

1. Register a new account.
2. Log in to RootLens.
3. Navigate to Websites.
4. Add a website name and URL.
5. Configure the available monitoring settings.
6. Run a manual scan or allow scheduled monitoring.
7. Review availability, response time and performance observations.
8. Investigate detected incidents.
9. Review RCA and AI recommendations.
10. Generate and download reports.

### Server Monitoring

1. Log in to RootLens.
2. Register a monitoring agent.
3. Enter a descriptive agent name.
4. Optionally associate the agent with a monitored website.
5. Securely retain the generated agent access token.
6. Download the monitoring agent.
7. Install Python and required dependencies on the authorized machine.
8. Follow the agent installation instructions.
9. Configure the correct backend endpoint and enter the agent token.
10. Open Server Monitoring to view real telemetry.

See [Agent Documentation](agent/README.md) for installation details.

The agent must remain running to submit new telemetry.

Never share agent access tokens publicly. Revoke unused or compromised tokens.

### Report Generation

1. Navigate to Reports.
2. Select the monitored website or infrastructure target.
3. Generate a report.
4. Review the human-readable preview.
5. Download the PDF, CSV or JSON export.

### Email Notifications

Configure notification preferences in the account settings.

When a qualifying incident or recovery event occurs, RootLens can queue an email containing relevant monitoring information.

Email delivery requires a correctly configured provider and either an active Celery worker or the cloud scheduler.

---

## Security and Privacy

RootLens is designed for authorized monitoring and account-specific access.

Security measures and practices include:

- JWT-based authentication.
- User-specific data ownership checks.
- Protected application routes.
- Individual monitoring agent access tokens.
- Agent token revocation.
- Server-side API credential management.
- Request validation.
- Account-scoped report access.
- Account-scoped telemetry access.
- Configurable CORS settings.
- Escaping dynamic HTML email content.
- Environment-based secret management.

### Responsible Monitoring

Only monitor websites and infrastructure that you own or are authorized to monitor.

Respect reasonable monitoring intervals and third-party service limits.

RootLens is not intended for intrusive penetration testing or unauthorized access to private infrastructure.

### Data Accuracy

RootLens does not generate fabricated CPU, RAM, disk or availability measurements.

Legacy synthetic monitoring records are excluded from live monitoring statistics.

Missing measurements and insufficient forecasting data should be clearly identified.

AI-generated hypotheses must not be presented as confirmed technical evidence.

---

## Testing and Validation

### Backend Tests

```bash
cd backend
python -m pytest
```

### Frontend Type Checking

```bash
cd frontend
npm run typecheck
```

### Frontend Link Verification

```bash
npm run check:links
```

### Frontend Linting

```bash
npm run lint
```

### Production Build

```bash
npm run build

---

## Deployment

RootLens is structured for independent frontend, backend, database and background-service deployment.

### Recommended Hosting Architecture

| Component      | Hosting Platform                |
| -------------- | ------------------------------- |
| Frontend       | Vercel                          |
| Backend API    | Render                          |
| PostgreSQL     | Supabase                        |
| Redis          | Upstash                         |
| Celery Worker  | Long-running background service |
| Celery Beat    | Long-running scheduler          |
| AI integration | Google Gemini                   |
| Email delivery | Brevo                           |

### Backend Deployment

Recommended Render configuration:

- Root directory: `backend`
- Runtime: Python
- Build command:

```bash
pip install -r requirements.txt
```

- Start command:

```bash
uvicorn app.main:app --host 0.0.0.0 --port $PORT
```

Configure all required backend environment variables.

Review the deployment definitions in `deploy/render.yaml`.

### Frontend Deployment

Recommended Vercel configuration:

- Framework: Next.js
- Root directory: `frontend`
- Environment variable:

```env
NEXT_PUBLIC_API_URL=https://your-backend-url/api/v1
```

Configure the deployed frontend origin in the backend CORS settings.

### Background Services

By default, continuous scheduled monitoring requires an active Celery Worker and Celery Beat scheduler.

A free backend web service alone does not provide a scheduler; the optional Cloudflare mode below can invoke bounded scheduled work through the API.

For demonstrations, background services may run locally while connected to the configured cloud database and Redis service. They will stop when the local machine is turned off.

### Optional Cloudflare Scheduled Mode

Celery remains the default. To run scheduled work without persistent Celery services:

1. Apply the database migration with `python -m alembic upgrade head`.
2. Set `SCHEDULED_EXECUTION_MODE=cloud` on the Render API and configure `CLOUD_CRON_HMAC_SECRET` with at least 32 random bytes. Keep the same mode on any remaining worker/beat services; suspend those services in cloud mode to save resources.
3. Configure `ROOTLENS_CRON_URL` in the Cloudflare Worker as the public HTTPS Render URL ending in `/internal/cron`. Store the same HMAC key as the Worker secret `ROOTLENS_CRON_HMAC_SECRET`.
4. From `cloudflare/`, deploy `wrangler.toml` and `worker.js` with Wrangler. The initial trigger runs every five minutes.

The endpoint rejects unsigned, stale and replayed requests. PostgreSQL uses a transaction-scoped advisory lock held on a dedicated connection to prevent overlapping runs; a persisted lease supports recovery after a runner stops unexpectedly. Work is processed in bounded scan/notification batches, and queued manual scans retry without Redis. Manual scans return queued and are processed on a later trigger. Cloud mode does not run Celery Beat work; Celery remains available by restoring `SCHEDULED_EXECUTION_MODE=celery` and starting its worker and beat services.

The Cloudflare Worker only relays a signed request; PostgreSQL and email credentials remain in Render. The Render endpoint must be reachable over HTTPS. Five-minute requests can keep a free Render web service awake and consume its monthly instance-hour allowance; verify current Render and Cloudflare quotas before enabling this mode. Work already in progress cannot be forcibly interrupted by the batch deadline, and email delivery remains at-least-once if a provider accepts a message but the database update fails.

### Production Email Configuration

Set `PUBLIC_APP_URL` to the deployed frontend HTTPS origin.

Verify:

- Brevo sender identity.
- API key permissions.
- Production outbound IP authorization.
- Logo accessibility.
- Incident and dashboard links.
- Reply-To and support addresses.
- Sender-domain authentication where applicable.


---

## Applications and Target Users

RootLens is suitable for:

- Individual website owners.
- Software developers.
- Freelancers managing client websites.
- Small development teams.
- IT administrators.
- Students and researchers.
- Educational demonstrations of AI-assisted monitoring.
- Authorized infrastructure monitoring.

---

## Advantages

- Centralized website and infrastructure monitoring.
- Real monitoring measurements.
- Automated incident detection.
- Evidence-based root cause investigation.
- AI-assisted troubleshooting.
- Historical performance visualization.
- Machine learning-based anomaly detection.
- Predictive performance analysis.
- Informative email notifications.
- Professional downloadable reports.
- Responsive and customizable interface.
- Separation of confirmed evidence and AI hypotheses.

---

## Limitations

- Public website monitoring cannot directly access private server resources.
- Internal monitoring requires an authorized agent.
- The agent must remain active to submit telemetry.
- Forecasting requires sufficient historical measurements.
- Predictions cannot guarantee future incident occurrence.
- Gemini-generated recommendations may require human verification.
- Third-party services are subject to quotas and availability.
- Continuous monitoring requires reliable background-service hosting.
- Network interruptions can affect monitoring and task execution.
- Report-email delivery is not currently implemented; reports are accessed through the dashboard.
- The platform is not a replacement for comprehensive enterprise observability systems.

---

## Future Scope

Potential future improvements include:

- Advanced time-series forecasting models.
- Improved model accuracy evaluation.
- Multi-service incident correlation.
- Application log and distributed tracing integrations.
- Container and Kubernetes monitoring.
- Additional notification channels.
- Configurable alert thresholds.
- Team collaboration and role-based access.
- Scheduled email report delivery.
- Advanced report customization.
- Expanded infrastructure monitoring integrations.
- Production observability and scalability improvements.

These are proposed future enhancements, not claims of currently implemented functionality.

---

## Screenshots

Recommended screenshots for project documentation:

- Landing page.
- Login and registration.
- Dashboard overview.
- Website monitoring.
- Server monitoring.
- Incident management.
- Root cause analysis.
- AI recommendations.
- Machine learning analytics.
- Professional PDF report.
- Branded email notification.
- Light and dark themes.

Add actual application screenshots to `docs/screenshots/` before embedding them in this README.

Do not publish screenshots containing API keys, access tokens, private user information or database credentials.

---

## References and Documentation

- [Next.js Documentation](https://nextjs.org/docs)
- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [Python Documentation](https://docs.python.org/3/)
- [PostgreSQL Documentation](https://www.postgresql.org/docs/)
- [Supabase Documentation](https://supabase.com/docs)
- [Redis Documentation](https://redis.io/docs/)
- [Upstash Documentation](https://upstash.com/docs)
- [Celery Documentation](https://docs.celeryq.dev/)
- [Scikit-learn Documentation](https://scikit-learn.org/stable/)
- [Google Gemini API Documentation](https://ai.google.dev/gemini-api/docs)
- [Google PageSpeed Insights](https://developers.google.com/speed/docs/insights/v5/about)
- [Brevo API Documentation](https://developers.brevo.com/)
- [SQLAlchemy Documentation](https://docs.sqlalchemy.org/)
- [Alembic Documentation](https://alembic.sqlalchemy.org/)

---

## Project Information

**Project Name:** RootLens

**Project Title:** AI-Assisted Website and Infrastructure Monitoring with Incident Detection, Root Cause Analysis and Predictive Analytics

**Project Type:** Academic Minor Project

**Domain:** Artificial Intelligence, Machine Learning, Full-Stack Web Development and IT Infrastructure Monitoring

**Repository:** [https://github.com/Omchandrakar0817/Root-lens](https://github.com/Omchandrakar0817/Root-lens)

---

## License

No license has been specified in the supplied project documentation. Review the repository for an applicable license before redistribution or reuse.

---

## Project Vision

**Monitor → Detect → Analyze → Predict → Resolve**

RootLens aims to transform raw monitoring measurements into understandable evidence, actionable insights and informed operational decisions.

**RootLens — Turning Monitoring Data into Actionable Insight.**
