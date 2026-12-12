"""Run a bounded and restartable local research update after the Shanghai close."""

import argparse
import json
import logging
import time
from datetime import date, datetime, timedelta
from datetime import time as clock_time
from uuid import uuid4

from app.core.config import settings
from app.core.db import make_engine
from app.core.normalize import parse_date, utc_now
from app.models import DailyRun, FetchRun, Observation, QuoteCapture, QuoteCaptureItem, Security, Watchlist
from app.pipelines.breadth import refresh_profit
from app.pipelines.ingest import ingest_call
from app.pipelines.market import refresh_screen, refresh_universe
from app.pipelines.quotes import capture
from app.providers.akshare import AKShareProvider
from app.providers.base import Call, FetchError
from app.providers.catalog import calls
from app.providers.ths_quotes import SOURCES
from app.repositories.observations import insert_identity
from app.services.breadth import build_pe_board
from app.services.candidate_screen import latest_screen
from app.services.market_board import make_board
from app.services.pick_feed import build_feed, publish
from app.services.ratings import SHANGHAI, local_date
from sqlalchemy import Engine, func, select, update
from sqlalchemy.orm import Session

log = logging.getLogger(__name__)
CALENDAR = Call("calendar", "新浪财经", "calendar_trade_date_hist_sina", {})
POST_CLOSE = clock_time(17)
LEASE = timedelta(minutes=20)
RETRY_DELAYS = (timedelta(minutes=15), timedelta(minutes=45))


def trade_days(provider: AKShareProvider) -> set[date]:
    result = provider.fetch(CALENDAR)
    return {day for row in result.rows if (day := parse_date(row.get("trade_date"))) is not None}


def update_candidate(days: set[date], now: datetime) -> date | None:
    today = now.date()
    if not days or today > max(days):
        return None
    return max(
        (day for day in days if day < today or (day == today and now.time() >= POST_CLOSE)), default=None
    )


def claim(engine: Engine, day: date, force: bool) -> str | None:
    now = utc_now()
    token = uuid4().hex
    with Session(engine) as session, session.begin():
        identity = day.isoformat()
        insert_identity(
            session,
            DailyRun,
            id=identity,
            started_utc=now,
            touched_utc=now,
            state="pending",
            token="",
            attempts=0,
            result={},
        )
        conditions = [
            DailyRun.id == identity,
            DailyRun.state.in_(("pending", "failed", "partial"))
            | ((DailyRun.state == "running") & (DailyRun.touched_utc < now - LEASE)),
        ]
        if force:
            conditions[1] |= DailyRun.state == "published"
        row = session.execute(
            update(DailyRun)
            .where(*conditions)
            .values(
                token=token,
                state="running",
                started_utc=now,
                touched_utc=now,
                attempts=DailyRun.attempts + 1,
                result={},
            )
        )
        if row.rowcount != 1:
            return None
    return token


def mark(engine: Engine, day: date, token: str, state: str, result: dict) -> bool:
    with Session(engine) as session, session.begin():
        touched = session.execute(
            update(DailyRun)
            .where(
                DailyRun.id == day.isoformat(),
                DailyRun.token == token,
            )
            .values(state=state, touched_utc=utc_now(), result=result)
        )
        return touched.rowcount == 1


def scheduled_retry(state: str, attempts: int, touched: datetime, now: datetime) -> bool:
    if state == "pending":
        return True
    if attempts > len(RETRY_DELAYS) or state == "published":
        return False
    if state == "running":
        return now - touched >= LEASE
    return state in {"failed", "partial"} and now - touched >= RETRY_DELAYS[max(attempts - 1, 0)]


def due(engine: Engine, day: date) -> bool:
    with Session(engine) as session:
        row = session.get(DailyRun, day.isoformat())
        return row is None or scheduled_retry(row.state, row.attempts, row.touched_utc, utc_now())


def complete_close(session: Session, day: date, members: set[str]) -> dict | None:
    rows = session.scalars(
        select(QuoteCapture)
        .where(
            QuoteCapture.source_id == SOURCES[settings().quote_provider],
            QuoteCapture.trade_day == day,
            QuoteCapture.mode == "close",
            QuoteCapture.scope == "universe",
        )
        .order_by(QuoteCapture.finished_utc.desc())
        .limit(6)
    )
    for row in rows:
        summary = row.payload
        if summary.get("linked") != len(members) or summary.get("requested") != len(members):
            continue
        identities = set(
            session.scalars(select(QuoteCaptureItem.security_id).where(QuoteCaptureItem.capture_id == row.id))
        )
        if identities == members:
            return summary
    return None


def normal_reporting_period(day: date) -> date:
    dates = [
        (date(day.year - 1, 10, 31), date(day.year - 1, 9, 30)),
        (date(day.year, 4, 30), date(day.year, 3, 31)),
        (date(day.year, 8, 31), date(day.year, 6, 30)),
        (date(day.year, 10, 31), date(day.year, 9, 30)),
    ]
    return max(period for deadline, period in dates if deadline <= day)


def maintain_screen(engine: Engine, day: date) -> str | None:
    if day != local_date():
        return None
    period = normal_reporting_period(day)
    with Session(engine) as session, session.begin():
        prior = latest_screen(session)
        if prior and prior.period >= period and utc_now() - prior.observed_utc < timedelta(days=7):
            return prior.id
        return refresh_screen(session, period).id


def targets(session: Session, budget: int, members: set[str], priority: set[str]) -> list[str]:
    attempts = dict(
        session.execute(
            select(FetchRun.security_id, func.max(FetchRun.attempted_at)).group_by(
                FetchRun.security_id,
            )
        ).all()
    )
    existing = set(
        session.scalars(
            select(Observation.security_id)
            .where(
                Observation.dataset == "income",
            )
            .distinct()
        )
    )
    identities = set(session.scalars(select(Security.id))) & members
    favored = identities & (priority | existing)
    screen = latest_screen(session)
    candidates = {item["security"] for item in screen.payload["candidates"]} if screen else set()
    new = sorted(
        identities - favored,
        key=lambda identity: (
            identity not in candidates,
            identity in attempts,
            attempts.get(identity),
            identity,
        ),
    )
    accustomed = sorted(
        favored,
        key=lambda identity: (
            identity not in priority,
            identity in attempts,
            attempts.get(identity),
            identity,
        ),
    )
    # Give the recurring selection a small exploration budget so new names also reach the pipeline.
    trial = min(len(new), budget // 4)
    return (accustomed[: budget - trial] + new)[:budget]


def refresh_security(engine: Engine, provider: AKShareProvider, identity: str, day: date) -> list[dict]:
    flow = []
    start = date(day.year - 3, 1, 1)
    only = {"profile", "income", "balance", "cashflow"}
    if settings().quote_provider == "tencent":
        only.update(("price", "valuation"))
    with Session(engine) as session:
        successes = dict(
            session.execute(
                select(FetchRun.dataset, func.max(FetchRun.retrieved_at))
                .where(
                    FetchRun.security_id == identity,
                    FetchRun.status.in_(("ok", "cached")),
                )
                .group_by(FetchRun.dataset)
            ).all()
        )
        same_day_pe = session.scalar(
            select(Observation.id)
            .where(
                Observation.security_id == identity,
                Observation.dataset == "valuation",
                Observation.natural_key == f"{day}:pe_ttm",
                Observation.quality == "validated",
            )
            .limit(1)
        )
    for call in calls(identity, start, day, day - timedelta(days=30), day):
        if call.dataset not in only or call.variant == "pb":
            continue
        window = 7 if call.dataset in {"income", "balance", "cashflow"} else 30
        recent = successes.get(call.dataset)
        if call.dataset in {"profile", "income", "balance", "cashflow"} and (
            recent is not None and utc_now() - recent < timedelta(days=window)
        ):
            continue
        if call.variant == "pe_ttm" and same_day_pe is not None:
            continue
        refresh = call.variant == "pe_ttm" and day == local_date()
        event = ingest_call(engine, provider, identity, call, start, day, refresh)
        flow.append({"dataset": call.dataset, "status": event["status"], "message": event["message"]})
    return flow


def run(engine: Engine, provider: AKShareProvider, day: date, budget: int, force: bool = False) -> dict:
    token = claim(engine, day, force)
    if token is None:
        return {"state": "already_running_or_published", "day": day.isoformat()}
    report = {"day": day.isoformat(), "refreshed": [], "failures": []}
    try:
        with Session(engine) as session, session.begin():
            universe = refresh_universe(session)
            member_ids = {row["security"] for row in universe.members}
        if budget:
            try:
                report["screen_id"] = maintain_screen(engine, day)
            except (FetchError, ValueError) as exc:
                report["failures"].append({"dataset": "earnings_screen", "message": type(exc).__name__})
        if day == local_date():
            period = normal_reporting_period(day)
            try:
                if budget:
                    report["profit_batches"] = refresh_profit(engine, settings(), period, skip_fresh=True)
            except (FetchError, ValueError) as exc:
                report["failures"].append({"dataset": "profit_archive", "message": type(exc).__name__})
            try:
                with Session(engine) as session:
                    quote_run = complete_close(session, day, member_ids)
                if quote_run is None:
                    quote_run = capture(engine, settings(), day, "close")
                else:
                    report["reused_close_capture"] = True
                report["quote_capture"] = {
                    key: quote_run[key] for key in ("id", "requested", "accepted", "source")
                }
                if quote_run["accepted"]:
                    try:
                        with Session(engine) as session, session.begin():
                            captured = session.get(QuoteCapture, quote_run["id"])
                            board = build_pe_board(session, period, captured)
                            report["pe_candidate_board_id"] = board.id
                    except ValueError as exc:
                        report["failures"].append({"dataset": "market_pe_board", "message": str(exc)})
                if quote_run["failed_requests"] or not quote_run["accepted"]:
                    report["failures"].append({"dataset": "paired_quote", "message": "incomplete_capture"})
            except (FetchError, ValueError) as exc:
                report["failures"].append({"dataset": "paired_quote", "message": type(exc).__name__})
        with Session(engine) as session:
            priority = {s for group in session.scalars(select(Watchlist)) for s in group.symbols}
            selected = targets(session, budget, member_ids, priority)
            report["universe_count"] = len(member_ids)
        for identity in selected:
            if not mark(engine, day, token, "running", report):
                return {**report, "state": "lease_lost"}
            flow = refresh_security(engine, provider, identity, day)
            report["refreshed"].append(identity)
            report["failures"].extend(
                {"security": identity, **row} for row in flow if row["status"] == "failed"
            )
        if not mark(engine, day, token, "running", report):
            return {**report, "state": "lease_lost"}
        config = settings()
        if report.get("pe_candidate_board_id") and config.quote_provider != "tencent":
            try:
                days = trade_days(provider)
                if day not in days:
                    raise ValueError("未核实交易日")
                with Session(engine) as session:
                    feed, closes = build_feed(
                        session, report["pe_candidate_board_id"], day, SOURCES[config.quote_provider]
                    )
                publish(config.data_dir, feed, closes, max(d for d in days if d < day))
                report["selection_day"] = day.isoformat()
            except (ValueError, FetchError, OSError) as exc:
                report["failures"].append({"dataset": "selection", "message": type(exc).__name__})
        with Session(engine) as session, session.begin():
            entry = make_board(session, market_day=day)
            report.update(
                {
                    "board_id": entry.id,
                    "coverage": entry.payload["coverage"],
                    "scored_coverage": entry.payload["scored_coverage"],
                    "eligible": entry.payload["eligible"],
                }
            )
            state = "published" if entry.publishable else "partial"
            if config.quote_provider != "tencent" and not report.get("selection_day"):
                state = "partial"
    except Exception as exc:
        log.exception("Daily update failed for %s", day)
        report["error"] = type(exc).__name__
        state = "failed"
    mark(engine, day, token, state, report)
    return {**report, "state": state}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, help="交易日，默认最近已收盘交易日")
    parser.add_argument("--budget", type=int, default=12, help="本次最多更新的股票数")
    parser.add_argument("--watch", action="store_true", help="本机进程常驻时，定期检查是否有新交易日")
    parser.add_argument("--force", action="store_true", help="允许重跑已发布日")
    args = parser.parse_args()
    if not 0 <= args.budget <= 40 or (args.watch and (args.date or args.force)):
        parser.error("预算应为 0–40，常驻模式不能指定单日或强制覆盖")
    logging.basicConfig(level=logging.INFO)
    engine = make_engine(settings())
    provider = AKShareProvider(settings())
    morning_attempts = {}
    try:
        while True:
            try:
                days = trade_days(provider)
                now = datetime.now(SHANGHAI)
                if (
                    args.watch
                    and settings().quote_provider == "ths"
                    and now.date() in days
                    and clock_time(9, 50) <= now.time() < clock_time(11, 30)
                    and morning_attempts.get(now.date(), 0) < 3
                ):
                    path = settings().data_dir / "ths" / f"{now.date()}-intraday.csv"
                    if path.exists():
                        morning_attempts[now.date()] = morning_attempts.get(now.date(), 0) + 1
                        try:
                            with Session(engine) as session, session.begin():
                                refresh_universe(session)
                            capture(engine, settings(), now.date(), "intraday")
                            morning_attempts[now.date()] = 3
                        except (FetchError, ValueError):
                            log.warning("盘中同花顺文件不可用")
                latest = update_candidate(days, now)
                if args.date and (not latest or args.date > latest or args.date not in days):
                    parser.error("指定日期需为交易日，且已过上海时间 17:00")
                selected = args.date or latest
                if selected and (not args.watch or due(engine, selected)):
                    result = run(engine, provider, selected, args.budget, args.force)
                    print(json.dumps(result, ensure_ascii=True), flush=True)
                    if not args.watch:
                        return int(result["state"] == "failed")
                elif not args.watch:
                    print(json.dumps({"state": "calendar_missing_or_not_closed"}))
                    return 1
            except FetchError:
                log.exception("Trading calendar unavailable")
                if not args.watch:
                    return 1
            time.sleep(300)
    finally:
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
