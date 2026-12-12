"""Authenticated, immutable daily research lists. Only paired Tonghuashun quotes."""

import json
import os
from datetime import date
from decimal import Decimal
from pathlib import Path
from tempfile import NamedTemporaryFile

from app.core.normalize import utc_now
from app.models import MarketPEBoard, Observation, QuoteCaptureItem, Security
from app.providers.ths_quotes import FILE, IFIND
from app.services.ratings import build_snapshot
from app.services.research import computed
from app.services.research_board import research_board
from app.services.selection import momentum, select_stocks
from fastapi.encoders import jsonable_encoder
from sqlalchemy import select

ALLOWED = (FILE, IFIND)


def build_feed(session, board_id, day, source):
    if source not in ALLOWED:
        raise ValueError("只接受同花顺行情")
    board, universe = research_board(session, session.get(MarketPEBoard, board_id))
    cap = board["captures"]
    if (
        board["mode"] != "close"
        or board["trade_day"] != day.isoformat()
        or cap["source"] != source
        or cap["linked"] != len(universe.members)
        or cap["requested"] != cap["linked"]
        or not board["entries"]
    ):
        raise ValueError("当日覆盖不完整")
    year = int(board["period"][:4]) - int(not board["period"].endswith("12-31"))
    catalog, views = [], {}
    covered = set(
        session.scalars(select(Observation.security_id).where(Observation.dataset == "income").distinct())
    )
    for member in universe.members:
        code = member["security"]
        item = {"id": code, "st": member["name_risk_warning"]}
        catalog.append(item)
        if code not in covered or item["st"]:
            continue
        rating = build_snapshot(session, session.get(Security, code), market_day=day)
        item["rating_id"] = code
        views["/ratings/" + code] = rating
        if rating["overall"] is None:
            continue
        for y in range(year - 2, year + 1):
            period = date(y, 12, 31)
            data = computed(session, code, period)
            if data["inputs"] and all(i["disclosed"] and i["disclosed"] < day for i in data["inputs"]):
                views[f"/securities/{code}/metrics?period={period}"] = jsonable_encoder(data)
    prices, morning = momentum(session, board)
    selection = select_stocks(board, catalog, views, prices, morning)
    picks = {p["security"] for g in selection["groups"] for p in g["picks"]}
    if not picks:
        raise ValueError("暂无可核验候选")
    rows = {r["security"]: r for r in board["entries"] if r["security"] in picks}
    closes = {
        symbol: values["close"]["value"]
        for symbol, values in session.execute(
            select(Observation.security_id, Observation.values)
            .join(QuoteCaptureItem, QuoteCaptureItem.observation_id == Observation.id)
            .where(
                QuoteCaptureItem.capture_id == cap["id"],
                Observation.source_id == source,
                Observation.period == day,
            )
        )
    }
    for group in selection["groups"]:
        group["available"] = group["label"] != "短期" or any(
            "last" in p and "close" in p for p in prices.values()
        )
    feed = {k: board[k] for k in ("id", "trade_day", "period", "ranked", "earnings", "captures")}
    feed.update(selection=selection, rows=rows, archives=len(covered), generated=utc_now().isoformat() + "Z")
    return feed, closes


def history(root: Path, source: str):
    if source not in ALLOWED:
        return []
    return sorted((root / "selections" / source.split(":")[0]).glob("????-??-??.json"), reverse=True)


def publish(root, feed, closes, previous_day):
    source = feed["captures"]["source"]
    if source not in ALLOWED:
        raise ValueError("行情源不符")
    day = date.fromisoformat(feed["trade_day"])
    folder = root / "selections" / source.split(":")[0]
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / f"{day}.json"
    if target.exists():
        return
    before = folder / f"{previous_day}.json"
    prior = json.loads(before.read_text("utf-8")) if before.exists() else None
    if prior and (prior["captures"]["source"] != source or prior["trade_day"] != str(previous_day)):
        prior = None
    for group in feed["selection"]["groups"]:
        old = (
            next((g for g in prior["selection"]["groups"] if g["label"] == group["label"]), None)
            if prior
            else None
        )
        codes = {p["security"] for p in group["picks"]}
        for p in group["picks"]:
            p["close"] = closes[p["security"]]
            p["streak"] = 1
        if not old or not old["available"] or not group["available"]:
            continue
        prior_picks = {p["security"]: p for p in old["picks"]}
        for pick in group["picks"]:
            last = prior_picks.get(pick["security"])
            pick["streak"] = last["streak"] + 1 if last else 1
            pick["new"] = last is None
        group["previous_day"] = str(previous_day)
        group["review"] = []
        for symbol, last in prior_picks.items():
            change = None
            if symbol in closes:
                change = float(round((Decimal(closes[symbol]) / Decimal(last["close"]) - 1) * 100, 2))
            group["review"].append(
                {"name": prior["rows"][symbol]["name"], "exit": symbol not in codes, "pct": change}
            )
    with NamedTemporaryFile("w", encoding="utf-8", dir=folder, delete=False) as out:
        json.dump(feed, out, ensure_ascii=False, allow_nan=False)
    try:
        os.replace(out.name, target)
    finally:
        Path(out.name).unlink(missing_ok=True)
