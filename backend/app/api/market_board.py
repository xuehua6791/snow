from app.api.routes import Database
from app.models import DailyRun, MarketPEBoard, QuoteCapture
from app.services.candidate_screen import latest_screen, ranked_candidates
from app.services.market_board import latest_board, universe_at
from fastapi import APIRouter, Query, Request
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


@router.get("/market-pe")
def market_pe(session: Database, limit: int = Query(30, ge=1, le=100)):
    board = session.scalar(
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
    if board is None:
        return None
    return {"id": board.id, **board.payload, "entries": board.payload["entries"][:limit]}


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
