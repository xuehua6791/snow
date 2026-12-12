from collections import Counter
from datetime import date
from typing import Annotated

from app.core.config import PRODUCT_STAGE, PRODUCT_VERSION
from app.core.normalize import security_id
from app.models import FetchRun, Observation, QualityCheck, Security, Source
from app.providers.catalog import DATASETS
from app.repositories.observations import latest_fetches, latest_rows
from app.schemas.public import Company, MetricReport, Quality, SecuritySummary, Statement, UpdateResult
from app.services.research import CORE, computed, report_inputs
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, or_, select, text
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/v1")


def database(request: Request):
    with Session(request.app.state.engine) as session:
        yield session


Database = Annotated[Session, Depends(database)]


def registered(session: Session, symbol: str) -> Security:
    try:
        identity = security_id(symbol)
    except ValueError as exc:
        raise HTTPException(422, detail=str(exc)) from exc
    security = session.get(Security, identity)
    if not security:
        raise HTTPException(404, detail="本地数据库暂无该证券")
    return security


def describe(security: Security) -> SecuritySummary:
    return SecuritySummary(id=security.id, code=security.code, exchange=security.exchange, name=security.name)


def expose(row: Observation) -> Statement:
    return Statement(
        dataset=row.dataset,
        period=row.period,
        kind=row.period_kind,
        disclosed=row.disclosed,
        upstream_updated=row.upstream_updated,
        source=row.source_id,
        revision=row.revision,
        quality=row.quality,
        retrieved_utc=row.retrieved_at,
        values=row.values,
    )


@router.get("/health")
def health(session: Database):
    revision = session.scalar(text("SELECT version_num FROM alembic_version"))
    if revision is None:
        raise HTTPException(503, detail="数据库尚未迁移")
    return {"status": "ok", "database_revision": revision}


@router.get("/version")
def version():
    return {"version": PRODUCT_VERSION, "stage": PRODUCT_STAGE}


@router.get("/securities", response_model=list[SecuritySummary])
def search(
    query: Annotated[str, Query(min_length=1, max_length=60)],
    session: Database,
    limit: Annotated[int, Query(ge=1, le=50)] = 15,
):
    value = query.strip()
    if not value:
        raise HTTPException(422, detail="请输入证券代码或名称")
    query_stmt = (
        select(Security)
        .where(
            or_(
                Security.code.startswith(value, autoescape=True),
                Security.id.startswith(value.upper(), autoescape=True),
                Security.name.contains(value, autoescape=True),
            )
        )
        .order_by(Security.code)
        .limit(limit)
    )
    return [describe(row) for row in session.scalars(query_stmt)]


@router.get("/securities/{symbol}", response_model=Company)
def company(symbol: str, session: Database):
    security = registered(session, symbol)
    snapshot = latest_rows(session, security.id, ("profile", "industry"))
    data = {}
    for row in snapshot:
        data.setdefault(row.dataset, expose(row))
    return Company(
        **describe(security).model_dump(), profile=data.get("profile"), industry=data.get("industry")
    )


@router.get("/securities/{symbol}/statements", response_model=list[Statement])
def statements(symbol: str, session: Database, period: date | None = None, as_of: date | None = None):
    identity = registered(session, symbol).id
    return [
        expose(row)
        for row in report_inputs(session, identity, as_of)
        if period is None or row.period == period
    ]


@router.get("/securities/{symbol}/metrics", response_model=MetricReport)
def metrics(symbol: str, session: Database, period: date | None = None, as_of: date | None = None):
    return computed(session, registered(session, symbol).id, period, as_of)


@router.get("/securities/{symbol}/market", response_model=list[Statement])
def market(symbol: str, session: Database, days: Annotated[int, Query(ge=1, le=120)] = 30):
    identity = registered(session, symbol).id
    rows = latest_rows(session, identity, ("price", "valuation", "dividend", "disclosure", "indicators"))
    counts: Counter[str] = Counter()
    exposed = []
    for row in rows:
        variant = next(iter(row.values)) if row.dataset == "valuation" else ""
        key = f"{row.dataset}:{variant}"
        if counts[key] < days:
            exposed.append(expose(row))
            counts[key] += 1
    return exposed


@router.get("/securities/{symbol}/updates", response_model=list[UpdateResult])
def updates(symbol: str, session: Database):
    identity = registered(session, symbol).id
    rows = latest_fetches(session, identity)
    failures = {
        (item.dataset, item.variant, item.source_id): item
        for item in latest_fetches(session, identity, "failed")
    }
    source_ids = {item.source_id for item in rows}
    publishers = {
        row.id: row.publisher
        for row in session.scalars(
            select(Source).where(Source.id.in_(source_ids)),
        )
    }
    last_success = {
        (dataset, variant, source): retrieved
        for dataset, variant, source, retrieved in session.execute(
            select(FetchRun.dataset, FetchRun.variant, FetchRun.source_id, func.max(FetchRun.retrieved_at))
            .where(FetchRun.security_id == identity, FetchRun.status.in_(("ok", "cached")))
            .group_by(FetchRun.dataset, FetchRun.variant, FetchRun.source_id),
        )
    }
    result = []
    for row in rows:
        key = (row.dataset, row.variant, row.source_id)
        failure = failures.get(key)
        result.append(
            UpdateResult(
                dataset=row.dataset,
                variant=row.variant,
                source=row.source_id,
                publisher=publishers[row.source_id],
                status=row.status,
                attempted_utc=row.attempted_at,
                retrieved_utc=row.retrieved_at,
                rows=row.rows,
                inserted=row.inserted,
                reason=row.message,
                last_success_utc=last_success.get(key),
                last_failure_utc=failure.attempted_at if failure else None,
                last_failure_reason=failure.message if failure else None,
            )
        )
    return result


@router.get("/securities/{symbol}/quality", response_model=Quality)
def quality(symbol: str, session: Database):
    identity = registered(session, symbol).id
    datasets_present = set(
        session.scalars(
            select(Observation.dataset).where(Observation.security_id == identity).distinct(),
        )
    )
    rows = latest_fetches(session, identity)
    run_ids = {item.id for item in rows}
    all_checks = list(session.scalars(select(QualityCheck).where(QualityCheck.run_id.in_(run_ids))))
    current = {}
    for row in report_inputs(session, identity):
        if row.dataset not in CORE or row.dataset in current:
            continue
        current[row.dataset] = {
            "known": sum(v["value"] is not None for v in row.values.values()),
            "total": len(row.values),
        }
    return Quality(
        datasets_present=sorted(datasets_present),
        datasets_missing=sorted(set(DATASETS) - datasets_present),
        latest_issue_counts=dict(Counter(item.rule for item in all_checks)),
        latest_issues=[
            {"rule": item.rule, "detail": item.detail, "severity": item.severity} for item in all_checks[:20]
        ],
        current_fields=current,
    )
