from datetime import date
from decimal import Decimal

from app.models import Observation
from app.repositories.observations import latest_rows
from app.services.financial import calculate, sector_policy
from sqlalchemy.orm import Session

CORE = ("income", "balance", "cashflow")


def values(rows: list[Observation], *, annual: bool) -> dict[str, Decimal | None]:
    result = {}
    for row in rows:
        if row.period_kind != (
            "point_in_time" if row.dataset == "balance" else "annual" if annual else "cumulative"
        ):
            continue
        result.update(
            {
                key: Decimal(item["value"]) if item["value"] is not None else None
                for key, item in row.values.items()
            }
        )
    return result


def report_inputs(session: Session, identity: str, as_of: date | None = None) -> list[Observation]:
    snapshots = latest_rows(session, identity, CORE, as_of=as_of)
    by_dataset_period = {}
    for row in snapshots:
        by_dataset_period.setdefault((row.dataset, row.period), row)
    return list(by_dataset_period.values())


def computed(session: Session, identity: str, period: date | None, as_of: date | None = None) -> dict:
    rows = report_inputs(session, identity, as_of)
    available = sorted({row.period for row in rows if row.period}, reverse=True)
    selected = period or (available[0] if available else None)
    if not selected or selected not in available:
        return {
            "period": selected,
            "annual": False,
            "sector": None,
            "metrics": {},
            "inputs": [],
            "available_periods": available,
        }
    previous_period = next(
        (
            other
            for other in available
            if (other.year, other.month, other.day) == (selected.year - 1, selected.month, selected.day)
        ),
        None,
    )
    annual = (selected.month, selected.day) == (12, 31)
    current = [row for row in rows if row.period == selected]
    previous = [row for row in rows if row.period == previous_period]
    # Profile observations have no asserted historical effective date.
    profile = [] if as_of else latest_rows(session, identity, ("industry",))
    sector = sector_policy(profile[0].values.get("classification") if profile else None)
    return {
        "period": selected,
        "annual": annual,
        "sector": sector,
        "available_periods": available,
        "metrics": calculate(
            values(current, annual=annual),
            values(previous, annual=annual) if previous else None,
            annual=annual,
            sector=sector,
        ),
        "inputs": [
            {
                "dataset": row.dataset,
                "period": row.period,
                "source": row.source_id,
                "revision": row.revision,
                "disclosed": row.disclosed,
                "retrieved_utc": row.retrieved_at,
                "quality": row.quality,
                "values": row.values,
            }
            for row in current + previous
        ],
    }
