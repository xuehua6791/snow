from uuid import uuid4

from app.api.routes import Database
from app.core.normalize import security_id, utc_now
from app.models import Security, Watchlist
from app.providers.base import FetchError
from app.providers.ths_share import ShareUnavailable, fetch_share, share_id
from app.services.watchlists import parse_import
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from sqlalchemy import select

router = APIRouter(prefix="/api/v1/watchlists")


class ImportSource(BaseModel):
    content: str = Field(min_length=1, max_length=160_000)


class WatchlistInput(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    symbols: list[str] = Field(min_length=1, max_length=500)


def present(row: Watchlist) -> dict:
    return {"id": row.id, "name": row.name, "symbols": row.symbols, "updated_utc": row.updated_utc}


@router.post("/preview")
def preview_import(source: ImportSource, session: Database):
    try:
        identity = share_id(source.content)
        result = fetch_share(identity) if identity else parse_import(source.content)
    except (ValueError, ShareUnavailable) as exc:
        raise HTTPException(422, str(exc)) from exc
    except FetchError as exc:
        raise HTTPException(502, str(exc)) from exc
    symbols = result["symbols"][:500]
    rows = session.scalars(select(Security.id).where(Security.id.in_(symbols)))
    result["available_symbols"] = sorted(rows)
    return result


@router.get("")
def watchlists(session: Database):
    return [
        present(row)
        for row in session.scalars(
            select(Watchlist).order_by(Watchlist.updated_utc.desc(), Watchlist.id).limit(100),
        )
    ]


def set_watchlist(row: Watchlist, request: WatchlistInput) -> None:
    name = request.name.strip()
    if not name:
        raise HTTPException(422, "请输入分组名称")
    try:
        symbols = list(dict.fromkeys(security_id(symbol) for symbol in request.symbols))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    row.name = name
    row.symbols = symbols
    row.updated_utc = utc_now()


@router.post("", status_code=201)
def create_watchlist(request: WatchlistInput, session: Database):
    row = Watchlist(id=uuid4().hex, created_utc=utc_now())
    set_watchlist(row, request)
    session.add(row)
    session.commit()
    return present(row)


@router.put("/{watchlist_id}")
def update_watchlist(watchlist_id: str, request: WatchlistInput, session: Database):
    row = session.get(Watchlist, watchlist_id)
    if row is None:
        raise HTTPException(404, "分组不存在")
    set_watchlist(row, request)
    session.commit()
    return present(row)
