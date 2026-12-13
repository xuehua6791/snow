from typing import Literal

from app.api.routes import Database
from app.models import DailyRun, MarketPEBoard, QuoteCapture
from app.services.candidate_screen import latest_screen, ranked_candidates
from app.services.market_board import latest_board, universe_at
from app.services.research_board import research_board
from fastapi import APIRouter, HTTPException, Query, Request
from sqlalchemy import select

router = APIRouter(prefix="/api/v1")


@router.get("/value-board")
def value_board(session: Database):
    published = latest_board(session, published_only=True)
    diagnostic = latest_board(session)
    daily = session.scalar(select(DailyRun).order_by(DailyRun.id.desc()).limit(1))
    return {
        "latest_update": (
            {"day": daily.id, "state": daily.state, "failures": len(daily.result.get("failures", []))}
            if daily
            else None
        ),
        "board": ({"id": published.id, **published.payload} if published else None),
        "research_preview": (
            {"id": diagnostic.id, **diagnostic.payload} if diagnostic and not diagnostic.publishable else None
        ),
    }


@router.get("/market-universe")
def market_universe(session: Database):
    universe = universe_at(session)
    if not universe:
        return None
    return {
        "id": universe.id,
        "observed_utc": universe.observed_utc,
        "source": universe.source,
        "size": len(universe.members),
    }


@router.get("/market-screen")
def market_screen(session: Database, limit: int = Query(30, ge=1, le=100)):
    row = latest_screen(session)
    if not row:
        return None
    info = row.payload
    return {
        **info,
        "id": row.id,
        "qualified": len(info["candidates"]),
        "candidates": ranked_candidates(info["candidates"])[:limit],
    }


@router.get("/market-quotes/status")
def quote_status(session: Database):
    result = {}
    for mode in ("intraday", "close"):
        entry = session.scalar(
            select(QuoteCapture)
            .where(
                QuoteCapture.mode == mode,
                QuoteCapture.scope == "universe",
            )
            .order_by(QuoteCapture.finished_utc.desc(), QuoteCapture.id.desc())
            .limit(1)
        )
        result[mode] = entry.payload if entry else None
    return result


def latest_pe_board(session: Database):
    return session.scalar(
        select(MarketPEBoard)
        .join(
            QuoteCapture,
            QuoteCapture.id == MarketPEBoard.capture_id,
        )
        .order_by(
            QuoteCapture.trade_day.desc(), QuoteCapture.finished_utc.desc(), MarketPEBoard.created_utc.desc()
        )
        .limit(1)
    )


@router.get("/market-pe")
def market_pe(session: Database, limit: int = Query(30, ge=1, le=100)):
    board = latest_pe_board(session)
    if board is None:
        return None
    return {"id": board.id, **board.payload, "entries": board.payload["entries"][:limit]}


@router.get("/market-research")
def market_research(
    session: Database,
    scope: Literal["all", "scored", "unscored"] = "all",
    query: str = Query("", max_length=60),
    offset: int = Query(0, ge=0),
    limit: int = Query(40, ge=1, le=100),
    board_id: str | None = Query(None, pattern="^[a-f0-9]{64}$"),
):
    board = session.get(MarketPEBoard, board_id) if board_id else latest_pe_board(session)
    if board is None:
        return None
    try:
        data, _ = research_board(session, board)
    except ValueError as exc:
        raise HTTPException(409, str(exc)) from exc
    scored = data.pop("entries")
    unscored = data.pop("unscored")
    rows = {"all": scored + unscored, "scored": scored, "unscored": unscored}[scope]
    term = query.strip().upper()
    if term:
        rows = [row for row in rows if term in row["security"] or term in row["name"].upper()]
    return {**data, "total": len(rows), "entries": rows[offset : offset + limit]}


@router.get("/operations/status")
def operations_status(request: Request, session: Database):
    worker = request.app.state.daily_worker
    daily = session.scalar(select(DailyRun).order_by(DailyRun.id.desc()).limit(1))
    return {
        "worker": worker.state,
        "enabled": worker.config.run_daily_worker,
        "last_day": daily.id if daily else None,
        "last_state": daily.state if daily else None,
    }
