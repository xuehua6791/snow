"""Export selected public research views for the personal offline Android package."""

import argparse
import json
import sys
from datetime import date, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))

from app.core.config import settings  # noqa: E402
from app.core.normalize import security_id, utc_now  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import MarketPEBoard, QuoteCapture, RatingRecord  # noqa: E402
from app.providers.akshare import AKShareProvider  # noqa: E402
from app.providers.base import Call, FetchError  # noqa: E402
from app.services.breadth import pe_board_payload  # noqa: E402
from app.services.explanations import template  # noqa: E402
from app.services.market_board import ST_NAMES, universe_at  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

PUBLIC_SYMBOLS = ("000786", "600206", "603960", "600103", "600519", "000333", "600036", "600887")


def shanghai_index(enabled: bool) -> tuple[set[str], dict]:
    if not enabled:
        return set(), {"status": "not_requested"}
    provider = AKShareProvider(settings().model_copy(update={"http_timeout": 8}))
    call = Call("index_members", "中证指数", "index_stock_cons_csindex", {"symbol": "000001"})
    try:
        result = provider.fetch(call)
        rows = [
            row
            for row in result.rows
            if row.get("指数代码") == "000001"
            and row.get("指数名称") in {"上证指数", "上证综指", "上证综合指数"}
            and row.get("日期")
        ]
        if not rows:
            return set(), {"status": "unavailable"}
        stamp = max(row["日期"] for row in rows)
        members = {
            security_id(str(row["成分券代码"]))
            for row in rows
            if row["日期"] == stamp and str(row["成分券代码"]).startswith("6")
        }
    except (FetchError, ValueError, TypeError, KeyError) as exc:
        print(f"上证指数成分读取失败：{exc}", file=sys.stderr)
        return set(), {"status": "unavailable"}
    if not members:
        return set(), {"status": "unavailable"}
    return members, {
        "status": "verified",
        "as_of": stamp,
        "source": f"akshare:{call.function}@{result.version}",
    }


def load(client: TestClient, path: str, params: dict | None = None):
    result = client.get("/api/v1" + path, params=params)
    result.raise_for_status()
    return result.json()


def archive(symbols: list[str], *, refresh_index: bool = False) -> dict:
    directory = []
    endpoints = {}
    config = settings().model_copy(update={"run_daily_worker": False})
    application = create_app(config)
    index_members, index_status = shanghai_index(refresh_index)
    with TestClient(application) as client, Session(application.state.engine) as session:
        board = load(client, "/value-board")
        market_pe = load(client, "/market-pe", {"limit": 100})
        if not market_pe or not market_pe.get("entries"):
            raise ValueError("当前源数据库没有已验证的市场 PE 快照")
        recorded = session.get(MarketPEBoard, market_pe["id"])
        capture = session.get(QuoteCapture, recorded.capture_id)
        complete = pe_board_payload(session, date.fromisoformat(market_pe["period"]), capture)
        if complete["entries"][:100] != market_pe["entries"] or complete["ranked"] != market_pe["ranked"]:
            raise ValueError("基础行情档案无法复现已保存的候选排序")
        market_pe["entries"] = complete["entries"]
        endpoints["/value-board"] = board
        endpoints["/market-pe"] = market_pe
        endpoints["/market-screen"] = load(client, "/market-screen", {"limit": 50})

        def include_rating(row: RatingRecord) -> None:
            path = "/ratings/" + row.id
            endpoints[path] = {"id": row.id, **row.payload}
            endpoints[path + "/explanation"] = template(row.payload)

        for symbol in symbols:
            identity = security_id(symbol)
            prefix = "/securities/" + identity
            profile = load(client, prefix)
            directory_row = {key: profile[key] for key in ("id", "code", "exchange", "name")}
            directory.append(directory_row)
            endpoints[prefix] = profile
            endpoints[prefix + "/statements"] = load(client, prefix + "/statements")
            quality = load(client, prefix + "/quality")
            quality["latest_issues"] = []
            endpoints[prefix + "/quality"] = quality
            updates = load(client, prefix + "/updates")
            for item in updates:
                for key in ("reason", "last_failure_reason"):
                    if item[key]:
                        item[key] = "来源请求失败，已保留既有数据。"
            endpoints[prefix + "/updates"] = updates
            quotes = load(client, prefix + "/market")
            endpoints[prefix + "/market"] = [row for row in quotes if row["dataset"] == "price"]
            base_metrics = load(client, prefix + "/metrics")
            base_metrics.pop("inputs", None)
            endpoints[prefix + "/metrics"] = base_metrics
            for period in base_metrics["available_periods"]:
                details = load(client, prefix + "/metrics", {"period": period})
                details.pop("inputs", None)
                endpoints[prefix + "/metrics?period=" + period] = details
            latest = session.scalar(
                select(RatingRecord)
                .where(
                    RatingRecord.security_id == identity,
                )
                .order_by(RatingRecord.as_of.desc(), RatingRecord.created_utc.desc())
                .limit(1)
            )
            if latest:
                include_rating(latest)
                directory_row["rating_id"] = latest.id

        allowed = {row["id"] for row in directory}
        for key in ("board", "research_preview"):
            data = board[key]
            if data:
                retained = []
                for result in data["entries"]:
                    if result["security"] not in allowed:
                        continue
                    stored = session.get(RatingRecord, result["snapshot_id"])
                    if stored and stored.security_id == result["security"]:
                        include_rating(stored)
                        retained.append(result)
                data["entries"] = retained
        known = {row["id"]: row for row in directory}
        universe = universe_at(session)
        if universe is None:
            raise ValueError("当前源数据库没有可核验的证券名单")
        catalog = []
        for row in universe.members:
            identity = row["security"]
            exchange, code = identity.split(".")
            catalog.append(
                {
                    **known.get(identity, {}),
                    "id": identity,
                    "code": code,
                    "exchange": exchange,
                    "name": row["name"],
                    "st": bool(ST_NAMES.match(row["name"].strip())),
                    "sse_composite": identity in index_members,
                }
            )
    return {
        "schema": 2,
        "metadata": {
            "exported_utc": utc_now().replace(tzinfo=timezone.utc).isoformat(),
            "quote_trade_day": market_pe["trade_day"],
            "companies": len(catalog),
            "company_archives": len(directory),
            "universe_observed_utc": universe.observed_utc.isoformat(),
            "sse_composite": index_status,
        },
        "directory": catalog,
        "endpoints": endpoints,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--symbols", nargs="+", default=PUBLIC_SYMBOLS)
    parser.add_argument("--refresh-index", action="store_true")
    args = parser.parse_args()
    if not 1 <= len(args.symbols) <= 20 or len({security_id(item) for item in args.symbols}) != len(
        args.symbols
    ):
        parser.error("证券代码应为 1–20 个不重复的公开样本")
    output = args.output.resolve()
    if output.is_relative_to(ROOT / "frontend" / "public"):
        parser.error("请将包含真实数据的安装包快照保存在 Git 工作树的构建目录之外")
    payload = archive(args.symbols, refresh_index=args.refresh_index)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    print(json.dumps(payload["metadata"], ensure_ascii=False))


if __name__ == "__main__":
    main()
