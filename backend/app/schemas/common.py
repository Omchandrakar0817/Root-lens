import uuid
from datetime import UTC, datetime, timedelta

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Message(BaseModel):
    detail: str


class UserCreate(BaseModel):
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    full_name: str = Field(min_length=1, max_length=120)


class UserLogin(BaseModel):
    email: EmailStr
    password: str


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=1, max_length=120)
    notify_email: bool | None = None
    theme: str | None = Field(default=None, pattern="^(system|light|dark)$")


class UserOut(ORMModel):
    id: uuid.UUID
    email: EmailStr
    full_name: str
    role: str
    is_active: bool
    notify_email: bool
    theme: str
    created_at: datetime


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    user: UserOut


class RefreshRequest(BaseModel):
    refresh_token: str


class WebsiteCreate(BaseModel):
    name: str = Field(min_length=1, max_length=160)
    url: str


class WebsiteUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=160)


class MonitoringUpdate(BaseModel):
    state: str = Field(pattern="^(active|paused|stopped)$")
    interval_seconds: int | None = Field(default=None, ge=300, le=86400)
    pagespeed_enabled: bool | None = None
    security_enabled: bool | None = None
    seo_enabled: bool | None = None


class WebsiteOut(ORMModel):
    id: uuid.UUID
    name: str
    url: str
    hostname: str
    monitoring_state: str
    latest_status: str
    latest_checked_at: datetime | None
    created_at: datetime
    interval_seconds: int | None = None


class AgentCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    website_id: uuid.UUID | None = None


class AgentNetworkIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    bytes_sent: int | None = Field(default=None, ge=0)
    bytes_recv: int | None = Field(default=None, ge=0)
    packets_sent: int | None = Field(default=None, ge=0)
    packets_recv: int | None = Field(default=None, ge=0)


class AgentProcessIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    pid: int | None = Field(default=None, ge=0)
    name: str | None = Field(default=None, max_length=128)
    cpu_percent: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    memory_percent: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)


class AgentMetricIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    recorded_at: datetime | None = None
    cpu_percent: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    memory_percent: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    disk_percent: float | None = Field(default=None, ge=0, le=100, allow_inf_nan=False)
    uptime_seconds: int | None = Field(default=None, ge=0)
    network: AgentNetworkIn = Field(default_factory=AgentNetworkIn)
    processes: list[AgentProcessIn] = Field(default_factory=list, max_length=20)
    logs: list[str] = Field(default_factory=list, max_length=50)

    @field_validator("recorded_at")
    @classmethod
    def validate_recorded_at(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return value
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("recorded_at must include a timezone")
        now = datetime.now(UTC)
        if value < now - timedelta(days=1) or value > now + timedelta(minutes=5):
            raise ValueError("recorded_at is outside the accepted time window")
        return value

    @field_validator("logs")
    @classmethod
    def validate_logs(cls, values: list[str]) -> list[str]:
        if any(len(value) > 500 for value in values):
            raise ValueError("log entries must be 500 characters or fewer")
        return values


class ReportRequest(BaseModel):
    website_id: uuid.UUID | None = None
    title: str | None = None
