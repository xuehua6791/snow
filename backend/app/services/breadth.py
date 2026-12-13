"""Market-wide PE diagnostics kept separate from detailed ValueCompass scores."""

import hashlib
import json
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict
from datetime import date, datetime
from decimal import Decimal

from app.core.normalize import number, parse_date, security_id, utc_now
from app.models import (
    EarningsScreen,
    MarketPEBoard,
    Observation,
    ProfitArchive,
    QuoteCapture,
    QuoteCaptureItem,
)
from app.repositories.observations import insert_identity
from app.services.candidate_screen import ranked_candidates
from app.services.ratings import comparable_year, numeric
from sqlalchemy import select
from sqlalchemy.orm import Session

D = Decimal
WEIGHTS = {"quality_percentile": D("0.60"), "low_pe_percentile": D("0.40")}
METHOD = "sector_quality_vs_pe_ttm_preview_v1"


def required_periods(period: date) -> tuple[date, ...]:
    if (period.month, period.day) == (12, 31):
        return (period,)
    return period, date(period.year - 1, 12, 31), comparable_year(period)


def prepare_profit(period: date, rows: list[dict]) -> tuple[dict, Counter]:
    entries = {}
    duplicates = set()
    rejected: Counter = Counter()
    for raw in rows:
        try:
            identity = security_id(raw["股票代码"])
            disclosed = parse_date(raw.get("公告日期"))
            income = number(raw.get("净利润"))
            if disclosed is None or income is None or disclosed <= period:
                raise ValueError("invalid period data")
        except (KeyError, AttributeError, ValueError, TypeError):
            rejected["invalid"] += 1
            continue
        entry = {"disclosed": disclosed.isoformat(), "parent_net_income_cny": str(income)}
        if identity in entries and entries[identity] != entry:
            duplicates.add(identity)
        entries.setdefault(identity, entry)
    for identity in duplicates:
        entries.pop(identity)
    rejected["ambiguous"] = len(duplicates)
    return entries, +rejected


def store_profit(
    session: Session, period: date, observed: datetime, source: str, entries: dict, rejected: dict
) -> ProfitArchive:
    payload = {"entries": entries, "rejected": dict(rejected)}
    key = hashlib.sha256(
        json.dumps(
            [
                period.isoformat(),
                observed.isoformat(),
                source,
                payload,
            ],
            sort_keys=True,
        ).encode()
    ).hexdigest()
    insert_identity(
        session, ProfitArchive, id=key, period=period, observed_utc=observed, source=source, payload=payload
    )
    return session.get(ProfitArchive, key)


def archives_at(session: Session, period: date, cutoff: datetime) -> list[ProfitArchive]:
    output = []
    for required in required_periods(period):
        row = session.scalar(
            select(ProfitArchive)
            .where(
                ProfitArchive.period == required,
                ProfitArchive.observed_utc < cutoff,
            )
            .order_by(ProfitArchive.observed_utc.desc(), ProfitArchive.id)
            .limit(1)
        )
        if row:
            output.append(row)
    return output


def paired_earnings(
    archives: list[ProfitArchive], symbol: str, trade_day: date
) -> tuple[Decimal | None, list]:
    if not archives or tuple(archive.period for archive in archives) != required_periods(archives[0].period):
        return None, []
    values = []
    for archive in archives:
        entry = archive.payload["entries"].get(symbol)
        if not entry or date.fromisoformat(entry["disclosed"]) >= trade_day or archive.period >= trade_day:
            return None, []
        values.append(entry)
    if len(values) == 1:
        return D(values[0]["parent_net_income_cny"]), values
    if len(values) != 3:
        return None, []
    current, annual, prior = (D(item["parent_net_income_cny"]) for item in values)
    return current + annual - prior, values


def rank_rows(candidates: list[dict]) -> list[dict]:
    sectors = defaultdict(list)
    for row in candidates:
        if row["industry"] and row["peer_percentile"] is not None:
            sectors[row["industry"]].append(row)
    eligible = []
    for peers in sectors.values():
        if len(peers) < 10:
            continue
        values = sorted(D(row["pe_ttm"]) for row in peers)
        for row in peers:
            multiple = D(row["pe_ttm"])
            mid = D(bisect_left(values, multiple) + bisect_right(values, multiple) - 1) / 2
            affordable = (1 - mid / (len(peers) - 1)) * 100
            score = WEIGHTS["quality_percentile"] * D(str(row["peer_percentile"]))
            score += WEIGHTS["low_pe_percentile"] * affordable
            eligible.append(
                {
                    **row,
                    "score": float(round(score, 2)),
                    "valuation_peers": len(peers),
                    "low_pe_percentile": float(round(affordable, 2)),
                }
            )
    return sorted(eligible, key=lambda row: (-row["score"], row["security"]))


def pe_board_payload(
    session: Session, period: date, capture: QuoteCapture, *, skipped: dict[str, str] | None = None
) -> dict:
    started = datetime.fromisoformat(capture.payload["started_utc"])
    archive = archives_at(session, period, started)
    if len(archive) != len(required_periods(period)):
        raise ValueError("快照开始前缺少同口径利润表，请完成财报采集后重新采集行情")
    screen = session.scalar(
        select(EarningsScreen)
        .where(
            EarningsScreen.period == period,
            EarningsScreen.observed_utc < started,
        )
        .order_by(EarningsScreen.observed_utc.desc(), EarningsScreen.id)
        .limit(1)
    )
    if screen is None:
        raise ValueError("快照开始前没有同报告期的初筛数据")
    candidates = {row["security"]: row for row in ranked_candidates(screen.payload["candidates"])}
    quote_rows = session.scalars(
        select(Observation)
        .join(
            QuoteCaptureItem,
            QuoteCaptureItem.observation_id == Observation.id,
        )
        .where(QuoteCaptureItem.capture_id == capture.id)
    )
    reasons: Counter[str] = Counter()
    heads = []
    positive = 0
    matched = 0
    for quote in quote_rows:
        earnings, evidence = paired_earnings(archive, quote.security_id, capture.trade_day)
        capital = numeric(quote, "market_cap")
        if earnings is None or capital is None or capital <= 0:
            reasons["unmatched_financials"] += 1
            if skipped is not None:
                skipped[quote.security_id] = "unmatched_financials"
            continue
        matched += 1
        if earnings <= 0:
            reasons["non_positive_ttm_profit"] += 1
            if skipped is not None:
                skipped[quote.security_id] = "non_positive_ttm_profit"
            continue
        positive += 1
        candidate = candidates.get(quote.security_id)
        if candidate is None:
            reasons["not_in_financial_screen"] += 1
            if skipped is not None:
                skipped[quote.security_id] = "not_in_financial_screen"
            continue
        heads.append(
            {
                **candidate,
                "market_cap_cny": str(capital),
                "net_income_ttm_cny": str(earnings),
                "pe_ttm": str(capital / earnings),
                "quote_observation_id": quote.id,
                "quote_timestamp_shanghai": quote.values["quote_timestamp_shanghai"],
                "earnings_inputs": evidence,
            }
        )
    ranked = rank_rows(heads)
    if skipped is not None:
        ranked_ids = {row["security"] for row in ranked}
        for row in heads:
            if row["security"] not in ranked_ids:
                skipped[row["security"]] = "insufficient_peers" if row["industry"] else "missing_industry"
    return {
        "method": METHOD,
        "formal": False,
        "period": period.isoformat(),
        "mode": capture.mode,
        "trade_day": capture.trade_day.isoformat(),
        "captures": capture.payload,
        "matched_financials": matched,
        "positive_pe": positive,
        "qualified_with_pe": len(heads),
        "ranked": len(ranked),
        "exclusions": dict(reasons),
        "weights": {key: str(value) for key, value in WEIGHTS.items()},
        "earnings": [
            {
                "id": a.id,
                "source": a.source,
                "period": a.period.isoformat(),
                "observed_utc": a.observed_utc.isoformat(),
            }
            for a in archive
        ],
        "entries": [{"rank": i, **row} for i, row in enumerate(ranked, 1)],
    }


def build_pe_board(session: Session, period: date, capture: QuoteCapture) -> MarketPEBoard:
    result = pe_board_payload(session, period, capture)
    result["entries"] = result["entries"][:100]
    key = hashlib.sha256(json.dumps(result, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    insert_identity(
        session, MarketPEBoard, id=key, capture_id=capture.id, created_utc=utc_now(), payload=result
    )
    return session.get(MarketPEBoard, key)
