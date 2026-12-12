"""Lightweight full-market screen explicitly separate from the valuation model."""

import hashlib
import json
from collections import Counter
from datetime import date, datetime, timezone

from app.core.normalize import number, parse_date, security_id
from app.models import EarningsScreen, UniverseSnapshot
from app.repositories.observations import insert_identity
from app.services.ratings import SHANGHAI
from sqlalchemy import select
from sqlalchemy.orm import Session


def latest_screen(session: Session) -> EarningsScreen | None:
    return session.scalar(
        select(EarningsScreen)
        .order_by(
            EarningsScreen.period.desc(),
            EarningsScreen.observed_utc.desc(),
            EarningsScreen.id,
        )
        .limit(1)
    )


def screen_report(
    period: date, rows: list[dict], universe: UniverseSnapshot, retrieved: datetime, source: str
) -> dict:
    day = retrieved.replace(tzinfo=timezone.utc).astimezone(SHANGHAI).date()
    members = {item["security"]: item for item in universe.members}
    accepted = {}
    duplicate = set()
    outside = 0
    reasons: Counter[str] = Counter()
    for raw in rows:
        try:
            identity = security_id(raw["股票代码"])
        except (KeyError, TypeError, AttributeError, ValueError):
            outside += 1
            continue
        if identity not in members:
            outside += 1
            continue
        if identity in accepted:
            duplicate.add(identity)
            continue
        try:
            stamp = parse_date(raw.get("最新公告日期"))
        except (TypeError, ValueError):
            stamp = None
        accepted[identity] = (raw, stamp)
    candidates = []
    covered = 0
    for identity, member in members.items():
        if member["name_risk_warning"]:
            reasons["name_risk_warning"] += 1
            continue
        if identity in duplicate:
            reasons["duplicate_source_security"] += 1
            continue
        if identity not in accepted:
            reasons["missing_source_report"] += 1
            continue
        raw, stamp = accepted[identity]
        if stamp is None or not period < stamp < day:
            reasons["disclosure_date_unavailable"] += 1
            continue
        try:
            revenue = number(raw.get("营业总收入-营业总收入"))
            profit = number(raw.get("净利润-净利润"))
            cash = number(raw.get("每股经营现金流量"))
            roe = number(raw.get("净资产收益率"), "percent")
        except ValueError:
            reasons["invalid_fields"] += 1
            continue
        if any(value is None for value in (revenue, profit, cash, roe)):
            reasons["missing_fields"] += 1
            continue
        covered += 1
        if min(revenue, profit, cash, roe) <= 0:
            reasons["non_positive_financial_inputs"] += 1
            continue
        candidates.append(
            {
                "security": identity,
                "name": member["name"],
                "industry": raw.get("所处行业"),
                "roe": str(roe),
                "net_income_cny": str(profit),
                "revenue_cny": str(revenue),
                "net_margin": str(profit / revenue),
                "operating_cash_per_share": str(cash),
                "disclosed": stamp.isoformat(),
            }
        )
    candidates.sort(key=lambda row: row["security"])
    return {
        "period": period.isoformat(),
        "source": source,
        "observed_utc": retrieved.isoformat(),
        "universe_size": len(members),
        "reported_rows": len(rows),
        "outside_universe": outside,
        "covered": covered,
        "excluded": dict(reasons),
        "candidates": candidates,
        "methodology": "positive_profit_cash_and_roe",
    }


def store_screen(
    session: Session, period: date, universe: UniverseSnapshot, retrieved: datetime, payload: dict
) -> EarningsScreen:
    key = hashlib.sha256(
        json.dumps([universe.id, payload], sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()
    insert_identity(
        session,
        EarningsScreen,
        id=key,
        universe_id=universe.id,
        observed_utc=retrieved,
        period=period,
        payload=payload,
    )
    return session.get(EarningsScreen, key)


def ranked_candidates(candidates: list[dict]) -> list[dict]:
    """Compare earnings strength within the source industry among qualified peers."""
    from bisect import bisect_left, bisect_right
    from collections import defaultdict
    from decimal import Decimal

    by_sector = defaultdict(list)
    for row in candidates:
        if row["industry"]:
            by_sector[row["industry"]].append(row)
    measurements = {}
    for peers in by_sector.values():
        if len(peers) < 10:
            continue
        measures = ("roe", "net_margin")
        ordered = {key: sorted(Decimal(row[key]) for row in peers) for key in measures}
        for row in peers:
            levels = []
            for key, values in ordered.items():
                raw = Decimal(row[key])
                midpoint = (bisect_left(values, raw) + bisect_right(values, raw) - 1) / 2
                levels.append(midpoint / (len(peers) - 1))
            measurements[row["security"]] = (round(50 * sum(levels), 2), len(peers))
    result = [
        {
            **row,
            "peer_percentile": measurements.get(row["security"], (None, None))[0],
            "peer_count": measurements.get(row["security"], (None, None))[1],
        }
        for row in candidates
    ]
    return sorted(
        result,
        key=lambda row: (
            row["peer_percentile"] is None,
            -(row["peer_percentile"] or 0),
            row["security"],
        ),
    )
