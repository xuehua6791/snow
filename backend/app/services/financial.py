from collections.abc import Callable
from dataclasses import dataclass
from decimal import Decimal

D = Decimal
Values = dict[str, Decimal | None]
DEBT = ("short_loans", "long_loans", "bonds", "lease_liability", "current_noncurrent_liab")
MARKET = ("pe", "pb", "dividend_yield", "fcf_yield")


@dataclass(frozen=True)
class Metric:
    value: str | None
    unit: str
    status: str


class Unavailable(ValueError):
    pass


def positive(value: Decimal) -> Decimal:
    if value == 0:
        raise Unavailable("zero_denominator")
    if value < 0:
        raise Unavailable("negative_denominator")
    return value


def growth(current: Decimal, previous: Decimal) -> Decimal:
    return current / positive(previous) - 1


def calculate(
    current: Values,
    previous: Values | None = None,
    *,
    annual: bool,
    sector: str,
    market: Values | None = None,
) -> dict[str, Metric]:
    """Market inputs must be verified by the caller to share one valuation reference date."""
    metrics = {}

    def value(key: str, source: Values | None = current) -> Decimal:
        if source is None:
            raise Unavailable("insufficient_history")
        result = source.get(key)
        if result is None:
            raise Unavailable("missing_input")
        if not result.is_finite():
            raise Unavailable("invalid_input")
        return result

    def old(key: str) -> Decimal:
        return value(key, previous)

    def average(key: str) -> Decimal:
        return (positive(value(key)) + positive(old(key))) / 2

    def ratio(numerator: str, denominator: str) -> Decimal:
        return value(numerator) / positive(value(denominator))

    def debt(source: Values | None = current) -> Decimal:
        components = [value(key, source) for key in DEBT]
        if any(item < 0 for item in components):
            raise Unavailable("invalid_input")
        return sum(components, D(0))

    def ebit() -> Decimal:
        interest = value("interest_expense")
        if interest < 0:
            raise Unavailable("invalid_input")
        return value("pretax") + interest

    def roic() -> Decimal:
        tax = value("income_tax") / positive(value("pretax"))
        if not 0 <= tax <= 1:
            raise Unavailable("invalid_tax_rate")
        invested = (
            positive(value("equity") + debt() - value("cash"))
            + positive(old("equity") + debt(previous) - old("cash"))
        ) / 2
        return ebit() * (1 - tax) / invested

    def fcf() -> Decimal:
        capex = value("capex")
        if capex < 0:
            raise Unavailable("invalid_input")
        return value("operating_cash") - capex

    def quoted(key: str) -> Decimal:
        if market is None:
            raise Unavailable("unmatched_market_date")
        return value(key, market)

    restricted = {
        "roe",
        "roa",
        "roic",
        "gross_margin",
        "fcf",
        "debt_asset_ratio",
        "interest_bearing_debt",
        "current_ratio",
        "interest_coverage",
        "fcf_yield",
    }

    def add(name: str, unit: str, formula: Callable[[], Decimal], *, annual_only: bool = False) -> None:
        try:
            if name in restricted and sector != "general":
                raise Unavailable(f"{sector}_rules_pending")
            if annual_only and not annual:
                raise Unavailable("annual_required")
            result = formula()
            metrics[name] = Metric(format(result, ".12g"), unit, "ok")
        except Unavailable as exc:
            metrics[name] = Metric(None, unit, str(exc))

    add("roe", "ratio", lambda: value("parent_net_income") / average("parent_equity"), annual_only=True)
    add("roa", "ratio", lambda: value("net_income") / average("assets"), annual_only=True)
    add("roic", "ratio", roic, annual_only=True)
    add("gross_margin", "ratio", lambda: 1 - ratio("cost", "revenue"))
    add("net_margin", "ratio", lambda: ratio("net_income", "revenue"))
    add("revenue_growth", "ratio", lambda: growth(value("revenue"), old("revenue")))
    add(
        "adjusted_profit_growth",
        "ratio",
        lambda: growth(value("adjusted_parent_profit"), old("adjusted_parent_profit")),
    )
    add("operating_cash_to_profit", "multiple", lambda: ratio("operating_cash", "net_income"))
    add("fcf", "CNY", fcf)
    add("debt_asset_ratio", "ratio", lambda: ratio("liability", "assets"))
    add("interest_bearing_debt", "CNY", debt)
    add("current_ratio", "multiple", lambda: ratio("current_assets", "current_liability"))
    add("interest_coverage", "multiple", lambda: ebit() / positive(value("interest_expense")))
    add("goodwill_to_equity", "ratio", lambda: ratio("goodwill", "equity"))
    add("pe", "multiple", lambda: positive(quoted("market_cap")) / positive(quoted("ttm_parent_income")))
    add("pb", "multiple", lambda: positive(quoted("market_cap")) / positive(quoted("parent_equity")))
    add(
        "dividend_yield",
        "ratio",
        lambda: quoted("ttm_cash_dividends_per_share") / positive(quoted("unadjusted_close")),
    )
    add("fcf_yield", "ratio", lambda: quoted("ttm_fcf") / positive(quoted("market_cap")))
    return metrics


def sector_policy(industry: str | None) -> str:
    if not industry:
        return "unknown_industry"
    if any(word in industry for word in ("银行", "金融", "证券", "保险", "资本市场", "货币")):
        return "financial"
    if "房地产" in industry:
        return "real_estate"
    if any(word in industry for word in ("采矿", "开采", "煤炭", "石油", "黑色金属冶炼")):
        return "cyclical"
    return "general"
