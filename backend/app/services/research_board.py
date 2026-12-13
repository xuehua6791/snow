"""Versioned research-priority view of an immutable market capture."""

from collections import Counter
from datetime import date, datetime
from decimal import Decimal

from app.models import MarketPEBoard, QuoteCapture, UniverseSnapshot
from app.services.breadth import METHOD, WEIGHTS, pe_board_payload
from sqlalchemy import select
from sqlalchemy.orm import Session

VERSION = "peer-midpoint-1000-v2"
REASONS = {
    "unmatched_financials": "缺少可配对的市值或已披露利润",
    "non_positive_ttm_profit": "近四季归母净利润不为正，无法比较正市盈率",
    "not_in_financial_screen": "未进入财报初筛，需核查披露、营收、利润、经营现金流及净资产收益率",
    "insufficient_peers": "财务或估值可比同行不足 10 家",
    "missing_industry": "缺少行业分类",
    "missing_quote": "当期没有可核验的行情",
    "name_risk_warning": "证券简称有风险标记，单独观察",
}


def midpoint(percentile: float, size: int) -> Decimal:
    """Convert an endpoint rank (0..100) into the midpoint of its rank interval."""
    if size < 10 or not 0 <= percentile <= 100:
        raise ValueError("同行数量或分位无效")
    return (Decimal(str(percentile)) * (size - 1) + 50) / size


def prioritize(rows: list[dict]) -> list[dict]:
    results = []
    for row in rows:
        quality = midpoint(row["peer_percentile"], row["peer_count"])
        value = midpoint(row["low_pe_percentile"], row["valuation_peers"])
        total = (quality * WEIGHTS["quality_percentile"] + value * WEIGHTS["low_pe_percentile"]) * 10
        if quality >= 50 and value >= 50:
            reason = "盈利能力和低市盈率分位均不低于同行中位，优先核对利润能否持续。"
        elif quality >= 50:
            reason = "盈利能力居同行前半，但市盈率相对较高，需核对增长能否支撑估值。"
        elif value >= 50:
            reason = "市盈率相对较低，但盈利能力偏弱，需排查利润下滑或周期高点。"
        else:
            reason = "盈利能力和低市盈率分位均低于同行中位，可先跟踪经营改善。"
        results.append(
            {
                **row,
                "score": float(round(total, 2)),
                "quality_percentile": float(round(quality, 2)),
                "value_percentile": float(round(value, 2)),
                "reason": reason,
            }
        )
    results.sort(key=lambda row: (-row["score"], row["security"]))
    for index, row in enumerate(results):
        if index == 0 or row["score"] != results[index - 1]["score"]:
            rank = index + 1
        row["rank"] = rank
    return results


def research_board(session: Session, board: MarketPEBoard) -> tuple[dict, UniverseSnapshot]:
    capture = session.get(QuoteCapture, board.capture_id)
    started = datetime.fromisoformat(capture.payload["started_utc"])
    universe = session.scalar(
        select(UniverseSnapshot)
        .where(UniverseSnapshot.observed_utc <= started)
        .order_by(UniverseSnapshot.observed_utc.desc(), UniverseSnapshot.id)
        .limit(1)
    )
    if universe is None or board.payload["method"] != METHOD:
        raise ValueError("缺少当期证券名单或评分方法不兼容")
    skipped = {}
    period = date.fromisoformat(board.payload["period"])
    original = pe_board_payload(session, period, capture, skipped=skipped)
    if original["entries"][:100] != board.payload["entries"] or original["ranked"] != board.payload["ranked"]:
        raise ValueError("无法复现已保存的候选排序")
    members = {row["security"]: row for row in universe.members}
    scored = {row["security"] for row in original["entries"]}
    if not (scored | skipped.keys()) <= members.keys():
        raise ValueError("证券名单与行情档案不匹配")
    unscored = []
    for identity, member in members.items():
        if identity in scored:
            continue
        code = skipped.get(identity, "missing_quote")
        if member["name_risk_warning"] and code == "not_in_financial_screen":
            code = "name_risk_warning"
        unscored.append(
            {
                "security": identity,
                "name": member["name"],
                "score": None,
                "reason_code": code,
                "reason": REASONS[code],
            }
        )
    return {
        **original,
        "id": board.id,
        "method": VERSION,
        "scale": 1000,
        "universe_id": universe.id,
        "universe_size": len(members),
        "entries": prioritize(original["entries"]),
        "unscored": unscored,
        "exclusions": dict(Counter(row["reason_code"] for row in unscored)),
    }, universe
