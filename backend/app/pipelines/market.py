import argparse
import json
from datetime import date
from decimal import Decimal

from app.core.config import settings
from app.core.db import make_engine
from app.providers.akshare import AKShareProvider
from app.providers.base import Call
from app.services.candidate_screen import screen_report, store_screen
from app.services.market_board import keep_universe, make_board, normalized_members, universe_at
from app.services.ratings import local_date
from sqlalchemy.orm import Session

UNIVERSE_CALL = Call("universe", "新浪财经", "stock_zh_a_spot_sina", {})


def refresh_universe(session: Session, *, refresh: bool = False):
    config = settings()
    provider = AKShareProvider(config.model_copy(update={"http_timeout": max(config.http_timeout, 80)}))
    result = provider.fetch(UNIVERSE_CALL, refresh=refresh)
    members = normalized_members(result.rows)
    if not members:
        raise ValueError("来源没有提供可识别的 A 股名单")
    row = keep_universe(
        session, members, f"akshare:{UNIVERSE_CALL.function}@{result.version}", result.retrieved_at
    )
    return row


def main() -> None:
    parser = argparse.ArgumentParser(description="更新真实 A 股名单或计算可追溯价值候选榜")
    actions = parser.add_subparsers(dest="action", required=True)
    universe = actions.add_parser("universe")
    universe.add_argument("--refresh", action="store_true")
    screen = actions.add_parser("screen")
    screen.add_argument("--period", type=date.fromisoformat, required=True)
    screen.add_argument("--refresh", action="store_true")
    board = actions.add_parser("board")
    board.add_argument("--as-of", type=date.fromisoformat)
    board.add_argument("--count", type=int, default=50)
    board.add_argument("--minimum-coverage", type=Decimal, default=Decimal("0.80"))
    args = parser.parse_args()
    engine = make_engine(settings())
    try:
        with Session(engine) as session, session.begin():
            if args.action == "universe":
                entry = refresh_universe(session, refresh=args.refresh)
                result = {
                    "id": entry.id,
                    "observed_utc": entry.observed_utc.isoformat(),
                    "source": entry.source,
                    "size": len(entry.members),
                }
            elif args.action == "screen":
                period = args.period
                if (period.month, period.day) not in {
                    (3, 31),
                    (6, 30),
                    (9, 30),
                    (12, 31),
                } or period >= local_date():
                    parser.error("请指定已结束的标准报告期")
                universe_row = universe_at(session)
                if not universe_row:
                    parser.error("请先更新 A 股证券名单")
                request = Call("screen", "东方财富", "stock_yjbb_em", {"date": period.strftime("%Y%m%d")})
                config = settings()
                provider = AKShareProvider(
                    config.model_copy(update={"http_timeout": max(config.http_timeout, 85)})
                )
                response = provider.fetch(request, refresh=args.refresh)
                source = f"akshare:{request.function}@{response.version}"
                result = screen_report(period, response.rows, universe_row, response.retrieved_at, source)
                entry = store_screen(session, period, universe_row, response.retrieved_at, result)
                result = {k: v for k, v in result.items() if k != "candidates"} | {
                    "id": entry.id,
                    "candidates": len(entry.payload["candidates"]),
                }
            else:
                if not 1 <= args.count <= 100 or not Decimal("0.80") <= args.minimum_coverage <= 1:
                    parser.error("数量应为 1–100，正式榜所需覆盖率不得低于 0.80")
                if args.as_of and not date(1990, 1, 1) <= args.as_of <= local_date():
                    parser.error("指定日期必须在 1990 年至今天之间")
                entry = make_board(
                    session, day=args.as_of, size=args.count, minimum_coverage=args.minimum_coverage
                )
                result = {"id": entry.id, **{k: v for k, v in entry.payload.items() if k != "entries"}}
        print(json.dumps(result, ensure_ascii=True))
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()
