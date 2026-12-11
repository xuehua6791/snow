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
        current = {row.period: row.observed_utc for row in archives_at(session, period, now)}
    for required in required_periods(period):
        if skip_fresh and required in current and now - current[required] < timedelta(days=7):
            continue
        response = provider.fetch(
            Call(
                "profit",
                "东方财富",
                "stock_lrb_em",
                {
                    "date": required.strftime("%Y%m%d"),
                },
            ),
            refresh=refresh,
        )
        entries, rejected = prepare_profit(required, response.rows)
        if not entries:
            raise ValueError("没有可核验的归母净利润记录")
        with Session(engine) as session, session.begin():
            row = store_profit(
                session,
                required,
                response.retrieved_at,
                f"akshare:stock_lrb_em@{response.version}",
                entries,
                rejected,
            )
            stored.append(
                {
                    "id": row.id,
                    "period": required.isoformat(),
                    "accepted": len(entries),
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
