import hashlib
import json
from datetime import date, datetime, time, timedelta

from app.models import FetchRun, Observation, Security, Source
from app.pipelines.normalize import FORMAT_VERSION, Row
from sqlalchemy import func, or_, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session


def insert_identity(session: Session, model, **values) -> None:
    # Target both supported databases without relying on a read-before-insert race.
    insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else pg_insert
    session.execute(insert(model).values(**values).on_conflict_do_nothing(index_elements=["id"]))


def ensure_security(session: Session, identity: str) -> Security:
    security = session.get(Security, identity)
    if security is None:
        exchange, code = identity.split(".")
        insert_identity(session, Security, id=identity, code=code, exchange=exchange)
        security = session.get(Security, identity)
    return security


def ensure_source(session: Session, source: str, publisher: str, version: str) -> None:
    if session.get(Source, source) is None:
        insert_identity(session, Source, id=source, publisher=publisher, adapter_version=version)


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
    period_start: date | None = None,
    period_before: date | None = None,
    observed_before: datetime | None = None,
    disclosed_before: date | None = None,
) -> list[Observation]:
    conditions = [Observation.security_id == identity, Observation.dataset.in_(datasets)]
    if source:
        conditions.append(Observation.source_id == source)
    if period_start is not None:
        conditions.append(Observation.period >= period_start)
    if period_before is not None:
        conditions.append(Observation.period < period_before)
    if observed_before is not None:
        conditions.append(Observation.retrieved_at < observed_before)
    if disclosed_before is not None:
        conditions.extend(
            (
                Observation.disclosed < disclosed_before,
                or_(Observation.upstream_updated.is_(None), Observation.upstream_updated < disclosed_before),
            )
        )
    if as_of == date.min:
        return []
    if as_of:
        cutoff = datetime.combine(as_of, time.min) - timedelta(hours=8)
        # Date-only announcements are usable from the next Shanghai calendar day.
        conditions.extend(
            (
                Observation.retrieved_at < cutoff,
                Observation.disclosed < as_of,
                or_(Observation.upstream_updated.is_(None), Observation.upstream_updated < as_of),
                or_(Observation.period.is_(None), Observation.period < as_of),
            )
        )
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


def latest_fetches(session: Session, identity: str, status: str | None = None) -> list[FetchRun]:
    conditions = [FetchRun.security_id == identity]
    if status:
        conditions.append(FetchRun.status == status)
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
        .where(*conditions)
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
