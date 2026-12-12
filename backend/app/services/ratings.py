import hashlib
import json
from datetime import date, datetime, time, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from app.core.config import settings
from app.core.normalize import utc_now
from app.engines.rating import configured_rules, evaluate
from app.models import Observation, RatingRecord, Security
from app.providers.tencent_quotes import DATASET_CLOSE, SOURCE
from app.providers.ths_quotes import SOURCES
from app.repositories.observations import insert_identity, latest_rows
from app.services.financial import Metric, calculate, sector_policy
from app.services.research import CORE, values
from sqlalchemy.orm import Session

SHANGHAI = ZoneInfo("Asia/Shanghai")
D = Decimal


def local_date() -> date:
    return datetime.now(SHANGHAI).date()


def observed_cutoff(day: date | None) -> datetime:
    if day is None:
        return utc_now()
    return datetime.combine(day, time.min, SHANGHAI).astimezone(timezone.utc).replace(tzinfo=None)


def reported(session: Session, security: str, day: date, cutoff: datetime) -> dict:
    rows = latest_rows(
        session,
        security,
        CORE,
        observed_before=cutoff,
        disclosed_before=day,
        period_start=date(day.year - 3, 1, 1),
        period_before=day,
    )
    output = {}
    for row in rows:
        output.setdefault(row.period, {}).setdefault(row.dataset, row)
    return output


def numeric(row: Observation | None, key: str) -> Decimal | None:
    cell = row.values.get(key) if row else None
    return D(cell["value"]) if isinstance(cell, dict) and cell.get("value") is not None else None


def comparable_year(day: date) -> date:
    return day.replace(year=day.year - 1) if (day.month, day.day) != (2, 29) else date(day.year - 1, 2, 28)


def ttm(reports: dict, period: date, dataset: str, field: str) -> tuple[Decimal | None, list[Observation]]:
    current = reports.get(period, {}).get(dataset)
    amount = numeric(current, field)
    if current is None or amount is None:
        return None, []
    if current.period_kind == "annual":
        return amount, [current]
    base = reports.get(date(period.year - 1, 12, 31), {}).get(dataset)
    prior = reports.get(comparable_year(period), {}).get(dataset)
    base_value, prior_value = numeric(base, field), numeric(prior, field)
    if not (
        current.period_kind == "cumulative"
        and base
        and base.period_kind == "annual"
        and prior
        and prior.period_kind == "cumulative"
        and base_value is not None
        and prior_value is not None
    ):
        return None, []
    return base_value + amount - prior_value, [current, base, prior]


def market_metrics(
    session: Session,
    identity: str,
    day: date,
    cutoff: datetime,
    sector: str,
    market_day: date | None = None,
) -> tuple:
    rules, _ = configured_rules()
    observations = latest_rows(
        session,
        identity,
        ("valuation", "price", DATASET_CLOSE),
        observed_before=cutoff,
        period_before=market_day + timedelta(days=1) if market_day else day,
        period_start=day - timedelta(days=rules["valuation_history_days"]),
    )
    by_day = {}
    vendor_pe = {}
    paired = {}
    provider = SOURCES[settings().quote_provider]
    for row in observations:
        if row.dataset == DATASET_CLOSE:
            if row.source_id == provider and row.period_kind == "close":
                paired.setdefault(row.period, row)
            continue
        field = next(iter(row.values)) if row.dataset == "valuation" else "close"
        if field == "pe_ttm":
            vendor_pe.setdefault(row.period, row)
        if provider == SOURCE and (
            field == "market_cap" or (field == "close" and row.values.get("adjustment") == "unadjusted")
        ):
            by_day.setdefault(row.period, {}).setdefault(field, row)
    for stamp, row in paired.items():
        by_day[stamp] = {"market_cap": row, "close": row}
    anchor = next(
        (
            stamp
            for stamp in sorted(by_day, reverse=True)
            if (market_day is None or stamp == market_day)
            and {"market_cap", "close"} <= set(by_day[stamp])
            and day - stamp <= timedelta(days=rules["maximum_market_age_days"])
        ),
        None,
    )
    if anchor is None:
        return {}, None, []
    quotes = by_day[anchor]
    market_cap = numeric(quotes["market_cap"], "market_cap")
    close = numeric(quotes["close"], "close")
    if market_cap is None or close is None or market_cap <= 0 or close <= 0:
        return {}, None, []
    rows = list({row.id: row for row in quotes.values()}.values())
    statements = reported(session, identity, anchor, cutoff)
    balance = next(
        (
            statements[period]["balance"]
            for period in sorted(statements, reverse=True)
            if "balance" in statements[period]
        ),
        None,
    )
    income_period = next(
        (period for period in sorted(statements, reverse=True) if "income" in statements[period]), None
    )
    cash_period = next(
        (period for period in sorted(statements, reverse=True) if "cashflow" in statements[period]), None
    )
    cutoff_period = anchor - timedelta(days=rules["maximum_annual_age_days"])
    if balance and balance.period < cutoff_period:
        balance = None
    income, income_rows = (
        ttm(statements, income_period, "income", "parent_net_income")
        if (income_period and income_period >= cutoff_period)
        else (None, [])
    )
    cash, cash_rows = (
        ttm(statements, cash_period, "cashflow", "operating_cash")
        if (cash_period and cash_period >= cutoff_period)
        else (None, [])
    )
    capex, capex_rows = (
        ttm(statements, cash_period, "cashflow", "capex")
        if (cash_period and cash_period >= cutoff_period)
        else (None, [])
    )
    coherent_capex = (
        capex is not None and capex >= 0 and all(numeric(item, "capex") >= 0 for item in capex_rows)
    )
    aligned = {
        "market_cap": market_cap,
        "unadjusted_close": close,
        "ttm_parent_income": income,
        "parent_equity": numeric(balance, "parent_equity"),
        "ttm_fcf": cash - capex if cash is not None and coherent_capex else None,
    }
    market = calculate({}, annual=False, sector=sector, market=aligned)
    metrics = {key: market[key] for key in ("pe", "pb", "fcf_yield")}
    rows.extend(income_rows + cash_rows + capex_rows)
    if balance:
        rows.append(balance)
    basis = numeric(vendor_pe.get(anchor), "pe_ttm")
    history = [
        (value, row)
        for stamp, row in vendor_pe.items()
        if stamp < anchor and (value := numeric(row, "pe_ttm")) is not None and value > 0
    ]
    if basis is not None and basis > 0 and len(history) >= rules["minimum_pe_history"]:
        percentile = (
            sum(value < basis for value, _ in history)
            + D("0.5") * sum(value == basis for value, _ in history)
        ) / len(history)
        metrics["historical_pe_percentile"] = Metric(str(percentile), "ratio", "ok")
        rows.extend([vendor_pe[anchor], *(row for _, row in history)])
    return metrics, anchor, rows


def build_snapshot(
    session: Session,
    security: Security,
    as_of: date | None = None,
    *,
    batch_started_utc: datetime | None = None,
    market_day: date | None = None,
) -> dict:
    current = batch_started_utc or utc_now()
    day = as_of or current.replace(tzinfo=timezone.utc).astimezone(SHANGHAI).date()
    cutoff = observed_cutoff(as_of) if as_of else current
    identity = security.id
    rules, _ = configured_rules()
    profiles = latest_rows(session, identity, ("industry", "profile"), observed_before=cutoff)
    industry = next((row for row in profiles if row.dataset == "industry"), None)
    profile = next((row for row in profiles if row.dataset == "profile"), None)
    classification = industry.values.get("classification") if industry else None
    sector = sector_policy(classification)
    reports = reported(session, identity, day, cutoff)
    annual = next(
        (
            period
            for period in sorted(reports, reverse=True)
            if period.month == 12
            and period.day == 31
            and (day - period).days <= rules["maximum_annual_age_days"]
        ),
        None,
    )
    current = list(reports.get(annual, {}).values()) if annual else []
    prior = list(reports.get(comparable_year(annual), {}).values()) if annual else []
    current_values = values(current, annual=True)
    metrics = calculate(
        current_values, values(prior, annual=True) if prior else None, annual=True, sector=sector
    )
    fcf = metrics["fcf"]
    revenue = current_values.get("revenue")
    if fcf.status == "ok" and revenue is not None and revenue > 0:
        metrics["fcf_margin"] = Metric(str(D(fcf.value) / revenue), "ratio", "ok")
    market, anchor, market_rows = market_metrics(session, identity, day, cutoff, sector, market_day)
    metrics.update(market)
    latest_balance = next(
        (reports[p]["balance"] for p in sorted(reports, reverse=True) if "balance" in reports[p]), None
    )
    equity = numeric(latest_balance, "parent_equity")
    security_status = profile.values.get("status") if profile else None
    risks = []
    if equity is not None and equity < 0:
        risks.append(
            {
                "code": "negative_parent_equity",
                "severity": "veto",
                "source": latest_balance.source_id,
                "observation_id": latest_balance.id,
            }
        )
    if security_status in {"delisted", "delisting_risk", "fraud_confirmed"}:
        risks.append(
            {
                "code": security_status,
                "severity": "veto",
                "source": profile.source_id,
                "observation_id": profile.id,
            }
        )
    if security_status is None:
        risks.append({"code": "security_status_unverified", "severity": "notice"})
    if anchor is None:
        risks.append({"code": "market_date_unmatched", "severity": "notice"})
    references = {
        r.id: r
        for r in current
        + prior
        + market_rows
        + [r for r in (profile, industry, latest_balance) if r is not None]
    }
    evidence = [
        {
            "id": row.id,
            "dataset": row.dataset,
            "source": row.source_id,
            "revision": row.revision,
            "digest": row.digest,
            "period": row.period.isoformat() if row.period else None,
            "disclosed": row.disclosed.isoformat() if row.disclosed else None,
            "retrieved_utc": row.retrieved_at.isoformat(),
        }
        for _, row in sorted(references.items())
    ]
    return {
        "security": identity,
        "name": profile.values["name"] if profile else None,
        "as_of": day.isoformat(),
        "historical": as_of is not None,
        "annual_period": annual.isoformat() if annual else None,
        "valuation_date": anchor.isoformat() if anchor else None,
        "industry": classification,
        "evidence": evidence,
        **evaluate(metrics, sector, risks),
    }


def save_snapshot(session: Session, snapshot: dict) -> str:
    digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    insert_identity(
        session,
        RatingRecord,
        id=digest,
        security_id=snapshot["security"],
        as_of=date.fromisoformat(snapshot["as_of"]),
        created_utc=utc_now(),
        payload=snapshot,
    )
    return digest
