import logging
from datetime import date
from uuid import uuid4

from app.api.routes import Database, registered
from app.core.config import settings
from app.core.normalize import security_id, utc_now
from app.models import Observation, RatingBatch, RatingRecord, Security
from app.services.explanations import explain
from app.services.ratings import build_snapshot, local_date, save_snapshot
from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy import select, text

router = APIRouter(prefix="/api/v1")
log = logging.getLogger(__name__)


class RatingRequest(BaseModel):
    as_of: date | None = None


class BatchRequest(RatingRequest):
    symbols: list[str] = Field(min_length=1, max_length=500)


def check_date(day: date | None) -> None:
    if day and not date(1990, 1, 1) <= day <= local_date():
        raise HTTPException(422, "评测日期须在 1990 年至今天之间")


@router.post("/securities/{symbol}/rating")
def rate_security(symbol: str, request: RatingRequest, session: Database):
    check_date(request.as_of)
    snapshot = build_snapshot(session, registered(session, symbol), request.as_of)
    identity = save_snapshot(session, snapshot)
    session.commit()
    return {"id": identity, **snapshot}


@router.get("/ratings/{snapshot_id}")
def get_snapshot(snapshot_id: str, session: Database):
    row = session.get(RatingRecord, snapshot_id)
    if row is None:
        raise HTTPException(404, "评测快照不存在")
    return {"id": row.id, **row.payload}


@router.get("/ratings/{snapshot_id}/evidence/{observation_id}")
def get_evidence(snapshot_id: str, observation_id: int, session: Database):
    rating = session.get(RatingRecord, snapshot_id)
    if rating is None or not any(row["id"] == observation_id for row in rating.payload["evidence"]):
        raise HTTPException(404, "证据不属于该快照")
    record = session.get(Observation, observation_id)
    if record is None:
        raise HTTPException(404, "证据缺失")
    return {
        "id": record.id,
        "source": record.source_id,
        "period": record.period,
        "disclosed": record.disclosed,
        "revision": record.revision,
        "values": record.values,
    }


def batch_response(batch: RatingBatch) -> dict:
    return {
        "id": batch.id,
        "as_of": batch.as_of,
        "total": len(batch.symbols),
        "finished": len(batch.symbols) == len(batch.results),
        "results": batch.results,
    }


@router.post("/rating-batches", status_code=201)
def new_batch(request: BatchRequest, session: Database):
    check_date(request.as_of)
    try:
        symbols = list(dict.fromkeys(security_id(symbol) for symbol in request.symbols))
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    batch = RatingBatch(
        id=uuid4().hex, symbols=symbols, results=[], as_of=request.as_of, created_utc=utc_now()
    )
    session.add(batch)
    session.commit()
    return batch_response(batch)


@router.get("/rating-batches/{batch_id}")
def get_batch(batch_id: str, session: Database):
    batch = session.get(RatingBatch, batch_id)
    if batch is None:
        raise HTTPException(404, "批量任务不存在")
    return batch_response(batch)


@router.post("/rating-batches/{batch_id}/run")
def run_batch(batch_id: str, session: Database, count: int = Query(10, ge=1, le=25)):
    if session.get_bind().dialect.name == "sqlite":
        session.execute(text("BEGIN IMMEDIATE"))
    batch = session.scalar(select(RatingBatch).where(RatingBatch.id == batch_id).with_for_update())
    if batch is None:
        raise HTTPException(404, "批量任务不存在")
    results = list(batch.results)
    start = len(results)
    for identity in batch.symbols[start : start + count]:
        security = session.get(Security, identity)
        if security is None:
            results.append({"security": identity, "status": "missing_security"})
            continue
        try:
            with session.begin_nested():
                snapshot = build_snapshot(session, security, batch.as_of, batch_started_utc=batch.created_utc)
                snapshot_id = save_snapshot(session, snapshot)
        except (ValueError, ArithmeticError):
            log.exception("Rating failed for %s", identity)
            results.append({"security": identity, "status": "invalid_input"})
            continue
        results.append(
            {
                "security": identity,
                "name": snapshot["name"],
                "id": snapshot_id,
                "status": snapshot["confidence"],
                "overall": snapshot["overall"],
                "groups": snapshot["groups"],
            }
        )
    batch.results = results
    session.commit()
    return batch_response(batch)


@router.get("/ratings/{snapshot_id}/explanation")
def get_explanation(snapshot_id: str, session: Database):
    record = session.get(RatingRecord, snapshot_id)
    if record is None:
        raise HTTPException(404, "评测快照不存在")
    return explain(record.payload, settings().local_model)
