import hashlib
import json
from datetime import date, datetime, time, timedelta

from app.models import FetchRun, Observation, Security, Source
from app.pipelines.normalize import FORMAT_VERSION, Row
from sqlalchemy import func, select
from sqlalchemy.orm import Session


def ensure_security(session: Session, identity: str) -> Security:
    security = session.get(Security, identity)
    if security is None:
        exchange, code = identity.split(".")
        security = Security(id=identity, code=code, exchange=exchange)
        session.add(security)
        session.flush()
    return security


def ensure_source(session: Session, source: str, publisher: str, version: str) -> None:
    if session.get(Source, source) is None:
        session.add(Source(id=source, publisher=publisher, adapter_version=version))
        session.flush()


def revision_digest(row: Row) -> str:
    encoded = json.dumps(
        [FORMAT_VERSION, row.raw, row.values],
        ensure_ascii=False,
        sort_keys=True,
        separators=(",", ":"),
        allow_nan=False,
    ).encode()
    return hashlib.sha256(encoded).hexdigest()


def store_rows(
    session: Session,
    security: Security,
    source: str,
    dataset: str,
    retrieved: datetime,
    rows: list[Row],
) -> tuple[int, int, int]:
    # Lock the stable identity for concurrent PostgreSQL writers. SQLite serializes writes.
    session.execute(select(Security.id).where(Security.id == security.id).with_for_update()).scalar_one()
    previous = {row.natural_key: row for row in latest_rows(session, security.id, (dataset,), source=source)}
    inserted = duplicates = stale = 0
    for row in rows:
        digest = revision_digest(row)
        existing = previous.get(row.key)
        if existing and existing.digest == digest:
            duplicates += 1
            continue
        if existing and existing.retrieved_at >= retrieved:
            stale += 1
            continue
        record = Observation(
            security_id=security.id,
            source_id=source,
            dataset=dataset,
            natural_key=row.key,
            period=row.period,
            disclosed=row.disclosed,
            upstream_updated=row.upstream_updated,
            period_kind=row.kind,
            digest=digest,
            retrieved_at=retrieved,
            raw=row.raw,
            values=row.values,
            quality=row.quality,
            revision=existing.revision + 1 if existing else 1,
        )
        session.add(record)
        previous[row.key] = record
        inserted += 1
        if dataset == "profile":
            security.name = row.values["name"]
    return inserted, duplicates, stale


def latest_rows(
    session: Session,
    identity: str,
    datasets: tuple[str, ...],
    *,
    as_of: date | None = None,
    source: str | None = None,
) -> list[Observation]:
    conditions = [Observation.security_id == identity, Observation.dataset.in_(datasets)]
    if source:
        conditions.append(Observation.source_id == source)
    if as_of:
        cutoff = datetime.combine(as_of, time.min) - timedelta(hours=8)
        # Date-only announcements are usable from the next Shanghai calendar day.
        conditions.extend((Observation.retrieved_at < cutoff, Observation.disclosed < as_of))
    window = (
        select(
            Observation.id,
            func.row_number()
            .over(
                partition_by=(Observation.source_id, Observation.dataset, Observation.natural_key),
                order_by=Observation.revision.desc(),
            )
            .label("position"),
        )
        .where(*conditions)
        .subquery()
    )
    query = (
        select(Observation)
        .join(window, Observation.id == window.c.id)
        .where(
            window.c.position == 1,
        )
        .order_by(Observation.period.desc().nulls_last(), Observation.id.desc())
    )
    return list(session.scalars(query))


def latest_fetches(session: Session, identity: str) -> list[FetchRun]:
    window = (
        select(
            FetchRun.id,
            func.row_number()
            .over(
                partition_by=(FetchRun.dataset, FetchRun.variant, FetchRun.source_id),
                order_by=(FetchRun.attempted_at.desc(), FetchRun.id.desc()),
            )
            .label("position"),
        )
        .where(FetchRun.security_id == identity)
        .subquery()
    )
    return list(
        session.scalars(
            select(FetchRun)
            .join(window, FetchRun.id == window.c.id)
            .where(
                window.c.position == 1,
            )
            .order_by(FetchRun.dataset, FetchRun.variant)
        )
    )
