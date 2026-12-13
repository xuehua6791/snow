"""Capture date-stamped prices and total capitalization as an auditable pair."""

import argparse
import json
from collections import Counter
from datetime import date, datetime
from uuid import uuid4

import requests
from app.core.config import Settings, settings
from app.core.db import make_engine
from app.core.normalize import security_id, utc_now
from app.models import Observation, QuoteCapture, QuoteCaptureItem, Security, Source
from app.pipelines.normalize import Row
from app.providers.base import FetchError
from app.providers.tencent_quotes import (
    DATASET_CLOSE,
    DATASET_INTRADAY,
    MAX_BATCH,
    POST_CLOSE,
    SOURCE,
    TZ,
    Quote,
    TencentQuotes,
    parse_response,
)
from app.providers.ths_quotes import FILE, IFIND, SOURCES, read_export, read_ifind
from app.repositories.observations import ensure_source, revision_digest
from app.services.market_board import universe_at
from sqlalchemy import Engine, func, insert, select, text
from sqlalchemy.orm import Session


def save_capture(
    engine: Engine,
    day: date,
    mode: str,
    scope: str,
    quotes: list[Quote],
    summary: dict,
    *,
    source: str = SOURCE,
) -> dict:
    publisher, version, price_field, cap_field, unit = {
        SOURCE: ("腾讯行情", "quote-layout-1", "3", "45", "亿元"),
        FILE: ("同花顺导入文件", "paired-cny-v1", "不复权价格(元)", "总市值(元)", "元"),
        IFIND: (
            "同花顺 iFinD",
            "close-shares-v1",
            "ths_close_price_stock",
            "ths_close_price_stock × ths_total_shares_stock",
            "元/股 × 股",
        ),
    }[source]
    dataset = DATASET_CLOSE if mode == "close" else DATASET_INTRADAY
    identifier = uuid4().hex
    with Session(engine) as session, session.begin():
        if engine.dialect.name == "sqlite":
            session.execute(text("BEGIN IMMEDIATE"))
        ensure_source(session, source, publisher, version)
        session.execute(select(Source.id).where(Source.id == source).with_for_update()).scalar_one()
        revisions = (
            select(Observation.security_id, func.max(Observation.revision).label("revision"))
            .where(
                Observation.source_id == source,
                Observation.dataset == dataset,
                Observation.period == day,
            )
            .group_by(Observation.security_id)
            .subquery()
        )
        prior = {
            row.security_id: row
            for row in session.scalars(
                select(Observation)
                .join(
                    revisions,
                    (Observation.security_id == revisions.c.security_id)
                    & (Observation.revision == revisions.c.revision),
                )
                .where(
                    Observation.source_id == source,
                    Observation.dataset == dataset,
                    Observation.period == day,
                )
            )
        }
        pending = []
        linked = {}
        for quote in quotes:
            values = {
                "close" if mode == "close" else "last": {
                    "value": str(quote.price),
                    "unit": "CNY/share",
                    "original_field": price_field,
                    "original_unit": "CNY/share",
                },
                "market_cap": {
                    "value": str(quote.capital),
                    "unit": "CNY",
                    "original_field": cap_field,
                    "original_unit": unit,
                },
                "quote_timestamp_shanghai": quote.stamp.isoformat() if quote.stamp else None,
            }
            row = Row(day.isoformat(), day, None, None, mode, quote.raw, values)
            digest = revision_digest(row)
            before = prior.get(quote.security)
            if before and before.digest == digest:
                linked[quote.security] = before.id
                continue
            if before and (
                before.retrieved_at >= quote.retrieved_utc
                or (
                    quote.stamp is not None
                    and before.values["quote_timestamp_shanghai"] > quote.stamp.isoformat()
                )
            ):
                continue
            pending.append(
                {
                    "security_id": quote.security,
                    "source_id": source,
                    "dataset": dataset,
                    "natural_key": row.key,
                    "period": day,
                    "disclosed": None,
                    "upstream_updated": None,
                    "period_kind": mode,
                    "revision": before.revision + 1 if before else 1,
                    "digest": digest,
                    "retrieved_at": quote.retrieved_utc,
                    "quality": "validated",
                    "raw": row.raw,
                    "values": values,
                }
            )
        if pending:
            created = session.execute(
                insert(Observation).returning(Observation.security_id, Observation.id),
                pending,
            )
            linked.update(created.all())
        result = {
            **summary,
            "id": identifier,
            "trade_day": day.isoformat(),
            "source": source,
            "mode": mode,
            "scope": scope,
            "stored": len(pending),
            "linked": len(linked),
        }
        session.add(
            QuoteCapture(
                id=identifier,
                source_id=source,
                trade_day=day,
                finished_utc=utc_now(),
                mode=mode,
                scope=scope,
                payload=result,
            )
        )
        session.flush()
        if linked:
            session.execute(
                insert(QuoteCaptureItem),
                [
                    {"capture_id": identifier, "security_id": symbol, "observation_id": observation}
                    for symbol, observation in linked.items()
                ],
            )
    return result


def capture(
    engine: Engine,
    config: Settings,
    day: date,
    mode: str,
    *,
    identities: list[str] | None = None,
    limit: int | None = None,
) -> dict:
    now = datetime.now(TZ)
    if day != now.date() or (mode == "close" and now.time() < POST_CLOSE):
        raise ValueError("行情快照只采集当天，收盘模式须等待上海时间 17:00")
    with Session(engine) as session:
        universe = universe_at(session)
        known = set(session.scalars(select(Security.id)))
    if identities is None and universe is None:
        raise ValueError("请先更新证券名单")
    selected = list(
        dict.fromkeys(identities if identities is not None else [row["security"] for row in universe.members])
    )
    selected = selected[:limit] if limit else selected
    if not selected or set(selected) - known:
        raise ValueError("行情请求包含未知证券")
    scope = "universe" if identities is None and limit is None else "sample"
    source = SOURCES[config.quote_provider]
    started = utc_now()
    extra = {}
    errors = Counter()
    failed = 0
    if source == FILE:
        accepted, extra = read_export(config, day, mode, selected)
    elif source == IFIND:
        accepted, extra = read_ifind(config, day, mode, selected)
    else:
        accepted = []
        quotes = TencentQuotes(config.http_timeout, config.request_interval)
        with requests.Session() as client:
            for start in range(0, len(selected), MAX_BATCH):
                batch = selected[start : start + MAX_BATCH]
                try:
                    body, observed = quotes.request(client, batch)
                    verified, rejected = parse_response(body, batch, day, observed, mode)
                except (FetchError, UnicodeError) as exc:
                    errors["request_failed"] += len(batch)
                    failed += 1
                    if "429" in str(exc) or "403" in str(exc):
                        errors["remaining_not_requested"] += len(selected) - start - len(batch)
                        break
                    continue
                accepted.extend(verified)
                errors.update(rejected)
    first = min((row.stamp for row in accepted if row.stamp is not None), default=None)
    last = max((row.stamp for row in accepted if row.stamp is not None), default=None)
    summary = {
        **extra,
        "requested": len(selected),
        "accepted": len(accepted),
        "failed_requests": failed,
        "rejected": dict(errors),
        "started_utc": started.isoformat(),
        "finished_utc": utc_now().isoformat(),
        "earliest_quote_shanghai": first.isoformat() if first else None,
        "latest_quote_shanghai": last.isoformat() if last else None,
        "accepted_by_exchange": dict(Counter(row.security[:2] for row in accepted)),
    }
    return save_capture(engine, day, mode, scope, accepted, summary, source=source)


def main() -> int:
    from app.pipelines.daily import trade_days
    from app.providers.akshare import AKShareProvider

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("intraday", "close"))
    parser.add_argument("symbols", nargs="*")
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.limit is not None and args.limit < 1:
        parser.error("样本数量必须为正")
    config = settings()
    day = datetime.now(TZ).date()
    if day not in trade_days(AKShareProvider(config)):
        parser.error("当地日期尚未核验为交易日")
    identities = [security_id(symbol) for symbol in args.symbols] or None
    engine = make_engine(config)
    try:
        result = capture(engine, config, day, args.mode, identities=identities, limit=args.limit)
        print(json.dumps(result, ensure_ascii=True))
        return 0 if result["accepted"] else 1
    except (FetchError, ValueError) as exc:
        parser.error(str(exc))
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
