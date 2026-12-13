from datetime import date, timedelta

from app.api.routes import Database, registered
from app.services.backtest import replay
from app.services.ratings import local_date
from fastapi import APIRouter, HTTPException, Query

router = APIRouter(prefix="/api/v1")


@router.get("/research/backtest")
def run_backtest(
    session: Database,
    start: date,
    end: date,
    benchmark: str,
    size: int = Query(10, ge=1, le=50),
    fee_bps: int = Query(10, ge=0, le=500),
):
    if not date(1990, 1, 1) <= start < end < local_date() or end - start > timedelta(days=366):
        raise HTTPException(422, "请输入 1990 年后且不超过一年的已结束区间")
    return replay(session, start, end, size, registered(session, benchmark).id, fee_bps)
