from datetime import date, timedelta
from secrets import compare_digest
from typing import Annotated

from app.api.ratings import get_batch, get_snapshot, new_batch, run_batch
from app.api.routes import Database, registered
from app.core.normalize import security_id
from app.pipelines.ingest import ingest_call
from app.providers.akshare import AKShareProvider
from app.providers.catalog import calls
from app.services.explanations import template
from app.services.market_board import ST_NAMES, universe_at
from app.services.ratings import build_snapshot, local_date, save_snapshot
from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request

router = APIRouter(prefix="/api/v1/mobile")


def authorize(request: Request, authorization: Annotated[str, Header()] = "") -> None:
    expected = request.app.state.config.mobile_token.get_secret_value()
    if not expected:
        raise HTTPException(503, "移动评测服务尚未启用")
    if not compare_digest(authorization.encode(), f"Bearer {expected}".encode()):
        raise HTTPException(401, "配对密钥无效")


@router.get("/directory", dependencies=[Depends(authorize)])
def directory(session: Database, query: Annotated[str, Query(min_length=1, max_length=60)]):
    value = query.strip().upper()
    if not value:
        raise HTTPException(422, "请输入证券代码或名称")
    universe = universe_at(session)
    if universe is None:
        raise HTTPException(503, "服务端暂无可核验的上市证券名单")
    matches = []
    for row in universe.members:
        identity = row["security"]
        exchange, code = identity.split(".")
        if value in identity or value in row["name"].upper():
            matches.append(
                {
                    "id": identity,
                    "code": code,
                    "exchange": exchange,
                    "name": row["name"],
                    "st": bool(ST_NAMES.match(row["name"].strip())),
                }
            )
    matches.sort(key=lambda row: (value not in {row["id"], row["code"]}, row["id"]))
    return {"observed_utc": universe.observed_utc, "matches": matches[:50]}


@router.post("/securities/{symbol}/rate", dependencies=[Depends(authorize)])
def rate(symbol: str, request: Request, session: Database):
    try:
        identity = security_id(symbol)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    universe = universe_at(session)
    member = (
        next((row for row in universe.members if row["security"] == identity), None) if universe else None
    )
    if not member:
        raise HTTPException(404, "服务端最新证券档案中没有该上市证券")
    universe_source = universe.source
    # Release the read transaction while the data adapters write their observations.
    session.rollback()
    lock = request.app.state.mobile_rating_lock
    if not lock.acquire(blocking=False):
        raise HTTPException(409, "已有个股更新正在运行，请稍后再试")
    try:
        config = request.app.state.config
        provider = AKShareProvider(config.model_copy(update={"http_timeout": min(config.http_timeout, 12)}))
        today = local_date()
        start = date(today.year - 3, 1, 1)
        quote_start = today - timedelta(days=21)
        selected = [
            call
            for call in calls(identity, start, today, quote_start, today)
            if call.dataset in {"profile", "income", "balance", "cashflow"}
            or (
                config.quote_provider == "tencent"
                and (
                    call.dataset == "price" or (call.dataset == "valuation" and call.variant == "market_cap")
                )
            )
        ]
        acquisitions = []
        for call in selected:
            event = ingest_call(request.app.state.engine, provider, identity, call, start, today, False)
            acquisitions.append({key: event[key] for key in ("dataset", "status", "rows", "retrieved_utc")})
        snapshot = build_snapshot(session, registered(session, identity), None)
        if member["name_risk_warning"]:
            snapshot["risks"].append(
                {
                    "code": "listed_name_risk_warning",
                    "severity": "notice",
                    "source": universe_source,
                }
            )
        snapshot_id = save_snapshot(session, snapshot)
        session.commit()
        return {
            "rating": {"id": snapshot_id, **snapshot},
            "explanation": template(snapshot),
            "acquisitions": acquisitions,
        }
    finally:
        lock.release()


@router.get("/rating-details/{snapshot_id}", dependencies=[Depends(authorize)])
def rating_details(snapshot_id: str, session: Database):
    rating = get_snapshot(snapshot_id, session)
    return {"rating": rating, "explanation": template(rating)}


for path, endpoint, method, status in (
    ("/rating-batches", new_batch, "POST", 201),
    ("/rating-batches/{batch_id}", get_batch, "GET", 200),
    ("/rating-batches/{batch_id}/run", run_batch, "POST", 200),
):
    router.add_api_route(
        path, endpoint, methods=[method], status_code=status, dependencies=[Depends(authorize)]
    )


@router.get("/selections", dependencies=[Depends(authorize)])
def selection_feed(request: Request):
    import json

    from app.providers.ths_quotes import SOURCES
    from app.services.pick_feed import history

    config = request.app.state.config
    source = SOURCES[config.quote_provider]
    files = history(config.data_dir, source)
    if not files:
        raise HTTPException(503, "尚无同花顺收盘选股")
    latest = json.loads(files[0].read_text("utf-8"))
    if latest["captures"]["source"] != source:
        raise HTTPException(503, "来源不匹配")
    recent = []
    for path in files[:21]:
        record = json.loads(path.read_text("utf-8"))
        if record["captures"]["source"] != source:
            continue
        recent.append(
            {
                "day": record["trade_day"],
                "groups": [
                    {
                        "label": g["label"],
                        "available": g["available"],
                        "names": [record["rows"][p["security"]]["name"] for p in g["picks"]],
                        "returns": [r["pct"] for r in g.get("review", []) if r["pct"] is not None],
                    }
                    for g in record["selection"]["groups"]
                ],
            }
        )
    return {**latest, "history": recent}
