from datetime import date, datetime
from typing import Any

from pydantic import BaseModel


class SecuritySummary(BaseModel):
    id: str
    code: str
    exchange: str
    name: str | None


class Statement(BaseModel):
    dataset: str
    period: date | None
    kind: str
    disclosed: date | None
    upstream_updated: date | None
    source: str
    jurisdiction: str = "CN"
    retrieved_utc: datetime
    revision: int
    quality: str
    values: dict[str, Any]


class Company(SecuritySummary):
    profile: Statement | None
    industry: Statement | None


class MetricValue(BaseModel):
    value: str | None
    unit: str
    status: str


class MetricReport(BaseModel):
    period: date | None
    annual: bool
    sector: str | None
    metrics: dict[str, MetricValue]
    inputs: list[dict[str, Any]]
    available_periods: list[date]


class UpdateResult(BaseModel):
    dataset: str
    variant: str
    source: str
    publisher: str
    status: str
    attempted_utc: datetime
    retrieved_utc: datetime | None
    rows: int
    inserted: int
    reason: str | None
    last_success_utc: datetime | None
    last_failure_utc: datetime | None
    last_failure_reason: str | None


class Quality(BaseModel):
    datasets_present: list[str]
    datasets_missing: list[str]
    latest_issue_counts: dict[str, int]
    latest_issues: list[dict[str, str]]
    current_fields: dict[str, dict[str, int]]
