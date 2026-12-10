import argparse
import json
from datetime import date, timedelta

from app.core.config import settings
from app.core.db import make_engine
from app.core.normalize import security_id, utc_now
from app.models import FetchRun, Observation, QualityCheck
from app.pipelines.normalize import Row, industry_from, normalize
from app.providers.akshare import VERSION, AKShareProvider
from app.providers.base import Call, Provider
from app.providers.catalog import STATEMENTS, calls
from app.repositories.observations import ensure_security, ensure_source, revision_digest, store_rows
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session


def prepare_rows(
    identity: str,
    call: Call,
    raw_rows: list[dict],
    start: date,
    end: date,
) -> tuple[list[Row], list[tuple[str, str]]]:
    groups = {}
    conflicts = set()
    issues = []
    for raw in raw_rows:
        try:
            code_field = {"profile": "A股代码", "disclosure": "代码"}.get(call.dataset, "SECURITY_CODE")
            reported = raw.get(code_field)
            if reported is not None and security_id(str(reported).zfill(6)) != identity:
                raise ValueError("源证券代码不匹配")
            row = normalize(call, raw)
            event_date = row.period if call.dataset != "disclosure" else row.disclosed
            if event_date and not start <= event_date <= end:
                continue
        except (ValueError, TypeError, KeyError) as exc:
            issues.append(("invalid_row", str(exc)))
            continue
        previous = groups.get(row.key)
        if previous is not None:
            same = revision_digest(previous) == revision_digest(row)
            issues.append(("duplicate_source_row" if same else "conflicting_source_rows", row.key))
            if not same:
                conflicts.add(row.key)
        else:
            groups[row.key] = row
    kept = [row for key, row in groups.items() if key not in conflicts]
    incomplete = sum(row.quality != "validated" for row in kept)
    if incomplete:
        issues.append(("incomplete_fields", f"{incomplete} 行存在缺失字段、口径或披露日期"))
    if not kept:
        issues.append(("no_usable_rows", "本次指定范围没有可用记录"))
    return kept, issues


def ingest_call(
    engine: Engine,
    provider: Provider,
    identity: str,
    call: Call,
    start: date,
    end: date,
    refresh: bool,
) -> dict:
    attempted = utc_now()
    retrieved = None
    status, message = "failed", None
    inserted = 0
    rows: list[Row] = []
    issues: list[tuple[str, str]] = []
    version = VERSION
    try:
        response = provider.fetch(call, refresh=refresh)
        version = response.version
        retrieved = response.retrieved_at
        rows, issues = prepare_rows(identity, call, response.rows, start, end)
        status = ("cached" if response.cached else "ok") if rows else "empty"
    except Exception as exc:
        message = str(exc)[:300]
        issues.append(("fetch_failed", message))
    source = f"akshare:{call.function}@{version}"
    try:
        with Session(engine) as session, session.begin():
            if engine.dialect.name == "sqlite":
                session.execute(text("BEGIN IMMEDIATE"))
            security = ensure_security(session, identity)
            ensure_source(session, source, call.publisher, version)
            if rows and retrieved is not None:
                inserted, _, stale = store_rows(session, security, source, call.dataset, retrieved, rows)
                if stale:
                    issues.append(("stale_revision", f"忽略 {stale} 条旧缓存或同时间冲突记录"))
                if call.dataset == "profile":
                    industry = industry_from(rows[0])
                    if industry:
                        store_rows(session, security, source, "industry", retrieved, [industry])
            run = FetchRun(
                security_id=identity,
                source_id=source,
                dataset=call.dataset,
                variant=call.variant,
                attempted_at=attempted,
                retrieved_at=retrieved,
                status=status,
                rows=len(rows),
                inserted=inserted,
                message=message,
            )
            session.add(run)
            session.flush()
            session.add_all(
                QualityCheck(
                    run_id=run.id,
                    severity="error" if status == "failed" else "warning",
                    rule=rule,
                    detail=detail[:400],
                )
                for rule, detail in issues
            )
    except SQLAlchemyError as exc:
        status, message, inserted = "failed", f"事务已回滚 ({type(exc).__name__})", 0
        with Session(engine) as session, session.begin():
            ensure_security(session, identity)
            ensure_source(session, source, call.publisher, version)
            run = FetchRun(
                security_id=identity,
                source_id=source,
                dataset=call.dataset,
                variant=call.variant,
                attempted_at=attempted,
                retrieved_at=None,
                status=status,
                rows=len(rows),
                inserted=0,
                message=message,
            )
            session.add(run)
            session.flush()
            session.add(
                QualityCheck(run_id=run.id, severity="error", rule="transaction_rollback", detail=message)
            )
    return {
        "security": identity,
        "dataset": call.dataset,
        "variant": call.variant,
        "source": source,
        "status": status,
        "rows": len(rows),
        "inserted": inserted,
        "message": message,
        "quality_checks": len(issues),
        "retrieved_utc": retrieved.isoformat() if retrieved else None,
    }


def bounds(engine: Engine, identity: str, start: date, incremental: bool) -> tuple[date, date]:
    if not incremental:
        return start, start
    with Session(engine) as session:
        price = session.scalar(
            select(func.max(Observation.period)).where(
                Observation.security_id == identity,
                Observation.dataset == "price",
            )
        )
        disclosure = session.scalar(
            select(func.max(Observation.disclosed)).where(
                Observation.security_id == identity,
                Observation.dataset == "disclosure",
            )
        )
    return tuple(max(start, value - timedelta(days=14)) if value else start for value in (price, disclosure))


def main() -> int:
    parser = argparse.ArgumentParser(description="获取并保存真实 A 股数据")
    parser.add_argument("symbols", nargs="+", type=security_id)
    parser.add_argument("--start", type=date.fromisoformat, default=date(date.today().year - 5, 1, 1))
    parser.add_argument("--end", type=date.fromisoformat, default=date.today())
    parser.add_argument("--refresh", action="store_true")
    parser.add_argument("--full", action="store_true")
    parser.add_argument(
        "--only",
        nargs="+",
        choices=(
            "profile",
            "price",
            *STATEMENTS,
            "valuation",
            "dividend",
            "disclosure",
        ),
    )
    args = parser.parse_args()
    if args.start > args.end:
        parser.error("开始日期晚于结束日期")
    engine = make_engine(settings())
    provider = AKShareProvider(settings())
    failed = False
    try:
        for identity in dict.fromkeys(args.symbols):
            price, notice = bounds(engine, identity, args.start, not args.full)
            for call in calls(identity, args.start, args.end, min(price, args.end), min(notice, args.end)):
                if args.only and call.dataset not in args.only:
                    continue
                event = ingest_call(engine, provider, identity, call, args.start, args.end, args.refresh)
                print(json.dumps(event, ensure_ascii=True), flush=True)
                failed |= event["status"] == "failed"
    finally:
        engine.dispose()
    return int(failed)


if __name__ == "__main__":
    raise SystemExit(main())
