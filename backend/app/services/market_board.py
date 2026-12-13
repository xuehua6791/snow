import hashlib
import json
import re
from collections import Counter
from datetime import date, timedelta, timezone
from decimal import Decimal

from app.core.normalize import security_id, utc_now
from app.models import MarketBoard, Observation, Security, UniverseSnapshot
from app.providers.tencent_quotes import DATASET_CLOSE
from app.repositories.observations import insert_identity
from app.services.ratings import (
    SHANGHAI,
    build_snapshot,
    configured_rules,
    local_date,
    observed_cutoff,
    save_snapshot,
)
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

SPECIAL_NAMES = re.compile(r"^(?:\*?ST|S\*?ST)|退市|退整理", re.IGNORECASE)
ST_NAMES = re.compile(r"^S?\*?ST", re.IGNORECASE)


def normalized_members(rows: list[dict]) -> list[dict]:
    by_id = {}
    for raw in rows:
        try:
            identity = security_id(raw["代码"])
            name = str(raw["名称"]).strip()
            if not name or len(name) > 160:
                continue
        except (KeyError, ValueError, AttributeError, TypeError):
            continue
        by_id.setdefault(
            identity,
            {"security": identity, "name": name, "name_risk_warning": bool(SPECIAL_NAMES.search(name))},
        )
    return [by_id[key] for key in sorted(by_id)]


def keep_universe(session: Session, members: list[dict], source: str, stamp) -> UniverseSnapshot:
    digest = hashlib.sha256(
        json.dumps([source, stamp.isoformat(), members], ensure_ascii=False).encode()
    ).hexdigest()
    insert_identity(session, UniverseSnapshot, id=digest, observed_utc=stamp, source=source, members=members)
    insert = sqlite_insert if session.get_bind().dialect.name == "sqlite" else pg_insert
    for start in range(0, len(members), 200):
        chunk = []
        for member in members[start : start + 200]:
            exchange, code = member["security"].split(".")
            chunk.append(
                {"id": member["security"], "code": code, "exchange": exchange, "name": member["name"]}
            )
        session.execute(insert(Security).values(chunk).on_conflict_do_nothing(index_elements=["id"]))
    return session.get(UniverseSnapshot, digest)


def universe_at(session: Session, day: date | None = None) -> UniverseSnapshot | None:
    query = select(UniverseSnapshot)
    if day:
        query = query.where(UniverseSnapshot.observed_utc < observed_cutoff(day))
    return session.scalar(query.order_by(UniverseSnapshot.observed_utc.desc(), UniverseSnapshot.id).limit(1))


def latest_board(session: Session, *, published_only: bool = False) -> MarketBoard | None:
    query = select(MarketBoard)
    if published_only:
        query = query.where(MarketBoard.publishable.is_(True))
    return session.scalar(query.order_by(MarketBoard.as_of.desc(), MarketBoard.created_utc.desc()).limit(1))


def make_board(
    session: Session,
    *,
    day: date | None = None,
    size: int = 50,
    minimum_coverage: Decimal = Decimal("0.80"),
    market_day: date | None = None,
) -> MarketBoard:
    today = local_date()
    if market_day and market_day < today:
        day = market_day + timedelta(days=1)
    cutoff = observed_cutoff(day)
    board_day = market_day or day or today
    universe = universe_at(session, day)
    scope = "observed_universe" if universe else "local_coverage"
    members = (
        universe.members
        if universe
        else [
            {"security": row.id, "name": row.name, "name_risk_warning": False}
            for row in session.scalars(select(Security).order_by(Security.id))
        ]
    )
    availability: dict[str, set[str]] = {}
    observed = session.execute(
        select(Observation.security_id, Observation.dataset)
        .where(
            Observation.dataset.in_(("income", "price", "valuation", DATASET_CLOSE)),
            Observation.period <= board_day,
            Observation.retrieved_at < cutoff,
        )
        .distinct()
    )
    for identity, dataset in observed:
        availability.setdefault(identity, set()).add(dataset)
    reasons: Counter[str] = Counter()
    ranked = []
    researched = 0
    for item in members:
        identity = item["security"]
        if item["name_risk_warning"]:
            reasons["name_risk_warning"] += 1
            continue
        present = availability.get(identity, set())
        if "income" not in present or (
            DATASET_CLOSE not in present and not {"price", "valuation"} <= present
        ):
            reasons["missing_foundation_data"] += 1
            continue
        security = session.get(Security, identity)
        snapshot = build_snapshot(
            session,
            security,
            day,
            batch_started_utc=cutoff if day is None else None,
            market_day=market_day,
        )
        if snapshot["valuation_date"] and snapshot["annual_period"]:
            researched += 1
        if snapshot["overall"] is None:
            reasons["veto" if snapshot["confidence"] == "veto" else "insufficient_scoring_data"] += 1
            continue
        ranked.append(snapshot)
    ranked.sort(key=lambda s: (-s["overall"], -s["groups"]["quality"]["score"], s["security"]))
    entries = []
    for position, snapshot in enumerate(ranked[:size], 1):
        identity = save_snapshot(session, snapshot)
        entries.append(
            {
                key: snapshot[key]
                for key in (
                    "security",
                    "name",
                    "industry",
                    "groups",
                    "overall",
                    "confidence",
                    "valuation_date",
                )
            }
            | {"rank": position, "snapshot_id": identity}
        )
    coverage = Decimal(researched) / len(members) if members else Decimal(0)
    scored_coverage = Decimal(len(ranked)) / len(members) if members else Decimal(0)
    market_days = sorted({item["valuation_date"] for item in entries if item["valuation_date"]})
    rules, _ = configured_rules()
    universe_day = (
        universe.observed_utc.replace(tzinfo=timezone.utc).astimezone(SHANGHAI).date()
        if (universe is not None)
        else None
    )
    payload = {
        "as_of": board_day.isoformat(),
        "scope": scope,
        "rules_version": rules["version"],
        "universe_id": universe.id if universe else None,
        "universe_source": universe.source if universe else None,
        "universe_observed_utc": universe.observed_utc.isoformat() if universe else None,
        "universe_size": len(members),
        "coverage": float(coverage),
        "scored_coverage": float(scored_coverage),
        "researched": researched,
        "eligible": len(ranked),
        "excluded": dict(reasons),
        "entries": entries,
        "market_dates": market_days,
        "required_market_date": market_day.isoformat() if market_day else None,
        "published": market_day is not None
        and universe_day == market_day
        and bool(entries)
        and scored_coverage >= minimum_coverage,
    }
    digest = hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    insert_identity(
        session,
        MarketBoard,
        id=digest,
        as_of=board_day,
        created_utc=utc_now(),
        publishable=payload["published"],
        payload=payload,
    )
    return session.get(MarketBoard, digest)
