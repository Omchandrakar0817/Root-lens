from functools import lru_cache
from typing import Literal

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    app_env: str = "development"
    app_name: str = "Incident RCA"
    api_v1_prefix: str = "/api/v1"
    cors_origins: str = "http://localhost:3000,http://127.0.0.1:3000"
    public_app_url: str = ""

    database_url: str = "postgresql+psycopg://postgres:postgres@localhost:5432/incident_rca"

    jwt_secret: str = "dev-only-access-secret-change-me-32"
    jwt_refresh_secret: str = "dev-only-refresh-secret-change-me-32"
    access_token_minutes: int = 20
    refresh_token_days: int = 7

    redis_url: str = "redis://localhost:6379/0"
    celery_broker_url: str = "redis://localhost:6379/0"
    celery_result_backend: str = "redis://localhost:6379/1"
    scheduled_execution_mode: Literal["celery", "cloud"] = "celery"
    cloud_cron_hmac_secret: str = ""
    cloud_cron_timestamp_tolerance_seconds: int = Field(default=300, ge=30, le=900)
    cloud_execution_max_seconds: int = Field(default=180, ge=15, le=600)
    cloud_execution_lease_seconds: int = Field(default=900, ge=60, le=1800)
    cloud_schedule_batch_size: int = Field(default=2, ge=1, le=20)
    cloud_manual_scan_batch_size: int = Field(default=2, ge=1, le=20)
    cloud_notification_batch_size: int = Field(default=5, ge=1, le=50)
    notification_lease_seconds: int = Field(default=180, ge=60, le=900)
    cloud_agent_batch_size: int = Field(default=25, ge=1, le=250)
    cloud_retention_batch_size: int = Field(default=250, ge=1, le=2500)
    cloud_manual_scan_max_attempts: int = Field(default=4, ge=1, le=10)
    cloud_nonce_retention_hours: int = Field(default=24, ge=1, le=168)

    gemini_api_key: str = ""
    gemini_model: str = "gemini-3.5-flash-lite"
    pagespeed_api_key: str = ""

    max_websites_per_user: int = 10
    min_monitor_interval_seconds: int = 300
    scan_timeout_seconds: int = 15
    max_response_bytes: int = 1_000_000
    max_scans_per_hour: int = 12
    agent_metric_retention_days: int = Field(default=30, ge=1, le=3650)
    anomaly_min_samples: int = 30
    max_redirects: int = 3
    scan_lease_seconds: int = 120
    worker_concurrency_hint: int = 2

    admin_email: str = ""
    admin_password: str = ""
    smtp_host: str = ""
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""
    smtp_from: str = ""
    smtp_use_tls: bool = True
    email_provider: str = "smtp"
    brevo_api_key: str = ""
    brevo_sender_email: str = ""
    brevo_sender_name: str = "RootLens"
    notification_reply_to: str = ""
    support_email: str = ""
    notification_cooldown_minutes: int = 30
    incident_cooldown_minutes: int = 30
    notification_max_attempts: int = 4

    @model_validator(mode="after")
    def validate_cloud_execution(self) -> "Settings":
        if self.scheduled_execution_mode == "cloud":
            if len(self.cloud_cron_hmac_secret.encode("utf-8")) < 32:
                raise ValueError("CLOUD_CRON_HMAC_SECRET must contain at least 32 bytes in cloud mode")
            if self.cloud_execution_lease_seconds <= self.cloud_execution_max_seconds:
                raise ValueError("CLOUD_EXECUTION_LEASE_SECONDS must exceed CLOUD_EXECUTION_MAX_SECONDS")
        return self

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        return self.app_env.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
