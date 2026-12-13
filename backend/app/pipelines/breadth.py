"""Prepare and build the broad PE research board without reusing unknown-date prices."""

import argparse
import json
from datetime import date, timedelta

from app.core.config import Settings, settings
from app.core.db import make_engine
from app.core.normalize import utc_now
from app.models import QuoteCapture
from app.providers.akshare import AKShareProvider
from app.providers.base import Call
from app.providers.eastmoney_bj import SOURCE as BJ_SOURCE
from app.providers.eastmoney_bj import profit_rows
from app.providers.ths_quotes import SOURCES
from app.services.breadth import archives_at, build_pe_board, prepare_profit, required_periods, store_profit
from app.services.ratings import local_date
from sqlalchemy import Engine, select
from sqlalchemy.orm import Session


def refresh_profit(
    engine: Engine,
    config: Settings,
    period: date,
    *,
    refresh: bool = False,
    skip_fresh: bool = False,
) -> list[dict]:
    provider = AKShareProvider(config.model_copy(update={"http_timeout": max(config.http_timeout, 85)}))
    stored = []
    now = utc_now()
    with Session(engine) as session:
        current = {row.period: row for row in archives_at(session, period, now)}
    for required in required_periods(period):
        prior = current.get(required)
        fresh = prior and now - prior.observed_utc < timedelta(days=7)
        if skip_fresh and not refresh and fresh and BJ_SOURCE in prior.source:
            continue
        if skip_fresh and not refresh and fresh:
            entries = {
                key: value for key, value in prior.payload["entries"].items() if not key.startswith("BJ.")
            }
            rejected = dict(prior.payload["rejected"])
            source = prior.source.split("+")[0]
            observed = prior.observed_utc
        else:
            response = provider.fetch(
                Call("profit", "东方财富", "stock_lrb_em", {"date": required.strftime("%Y%m%d")}),
                refresh=refresh,
            )
            entries, rejected = prepare_profit(required, response.rows)
            source = f"akshare:stock_lrb_em@{response.version}"
            observed = response.retrieved_at
        if not entries:
            raise ValueError("没有可核验的沪深归母净利润记录")
        bj, excluded = prepare_profit(required, profit_rows(required, config.http_timeout))
        if not bj or any(not symbol.startswith("BJ.") for symbol in bj):
            raise ValueError("没有可核验的北交所归母净利润记录")
        entries.update(bj)
        rejected.update({f"bj_{key}": value for key, value in excluded.items()})
        with Session(engine) as session, session.begin():
            row = store_profit(
                session, required, max(observed, utc_now()), source + "+" + BJ_SOURCE, entries, rejected
            )
            stored.append(
                {
                    "id": row.id,
                    "period": required.isoformat(),
                    "accepted": len(entries),
                    "beijing": len(bj),
                    "rejected": dict(rejected),
                }
            )
    return stored


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("profit", "rank"))
    parser.add_argument("--period", required=True, type=date.fromisoformat)
    parser.add_argument("--mode", default="intraday", choices=("intraday", "close"))
    parser.add_argument("--refresh", action="store_true")
    args = parser.parse_args()
    period = args.period
    if not date(1991, 1, 1) <= period < local_date() or (period.month, period.day) not in {
        (3, 31),
        (6, 30),
        (9, 30),
        (12, 31),
    }:
        parser.error("请选择已结束的标准财报期")
    config = settings()
    engine = make_engine(config)
    try:
        if args.action == "profit":
            for result in refresh_profit(engine, config, period, refresh=args.refresh):
                print(json.dumps(result, ensure_ascii=True), flush=True)
        else:
            with Session(engine) as session, session.begin():
                capture = session.scalar(
                    select(QuoteCapture)
                    .where(
                        QuoteCapture.scope == "universe",
                        QuoteCapture.source_id == SOURCES[config.quote_provider],
                        QuoteCapture.mode == args.mode,
                    )
                    .order_by(QuoteCapture.finished_utc.desc(), QuoteCapture.id)
                    .limit(1)
                )
                if not capture:
                    raise ValueError("请先完成行情整批采集")
                board = build_pe_board(session, period, capture)
                print(
                    json.dumps(
                        {
                            "id": board.id,
                            **{key: value for key, value in board.payload.items() if key != "entries"},
                        },
                        ensure_ascii=True,
                    )
                )
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
