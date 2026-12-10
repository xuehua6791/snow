from decimal import Decimal

from app.services.financial import calculate, sector_policy

# Synthetic financial inputs only.
D = Decimal
CURRENT = {
    key: D(str(value))
    for key, value in {
        "revenue": 120,
        "cost": 75,
        "net_income": 20,
        "parent_net_income": 18,
        "adjusted_parent_profit": 15,
        "pretax": 25,
        "income_tax": 5,
        "interest_expense": 4,
        "operating_cash": 28,
        "capex": 8,
        "assets": 220,
        "liability": 110,
        "equity": 110,
        "parent_equity": 100,
        "current_assets": 70,
        "current_liability": 35,
        "cash": 10,
        "goodwill": 5,
        "short_loans": 10,
        "long_loans": 20,
        "bonds": 5,
        "lease_liability": 3,
        "current_noncurrent_liab": 2,
    }.items()
}
PREVIOUS = CURRENT | {
    "parent_equity": D(80),
    "assets": D(180),
    "revenue": D(100),
    "adjusted_parent_profit": D(10),
    "equity": D(90),
}
MARKET_VALUES = {
    "market_cap": D(200),
    "ttm_parent_income": D(20),
    "parent_equity": D(100),
    "ttm_cash_dividends_per_share": D(1),
    "unadjusted_close": D(20),
    "ttm_fcf": D(10),
}


def test_financial_calculations():
    report = calculate(CURRENT, PREVIOUS, annual=True, sector="general", market=MARKET_VALUES)
    expected = {
        "roe": ".2",
        "roa": ".1",
        "gross_margin": ".375",
        "net_margin": ".166666666667",
        "revenue_growth": ".2",
        "adjusted_profit_growth": ".5",
        "operating_cash_to_profit": "1.4",
        "fcf": "20",
        "debt_asset_ratio": ".5",
        "interest_bearing_debt": "40",
        "current_ratio": "2",
        "interest_coverage": "7.25",
        "goodwill_to_equity": ".0454545454545",
        "roic": ".178461538462",
        "pe": "10",
        "pb": "2",
        "dividend_yield": ".05",
        "fcf_yield": ".05",
    }
    assert set(report) == set(expected)
    for name, value in expected.items():
        assert report[name].status == "ok"
        assert D(report[name].value) == D(value)


def test_loss_and_missing_are_not_zero():
    report = calculate(
        CURRENT | {"revenue": D(0), "net_income": D(-1), "goodwill": None}, annual=True, sector="general"
    )
    assert report["net_margin"].status == "zero_denominator"
    assert report["operating_cash_to_profit"].status == "negative_denominator"
    assert report["goodwill_to_equity"].status == "missing_input"
    assert report["roe"].status == "insufficient_history"
    assert report["pe"].status == "unmatched_market_date"
    assert not any(report[key].value is not None for key in ("roe", "pe", "goodwill_to_equity"))


def test_quarter_and_sector_policies():
    report = calculate(CURRENT, PREVIOUS, annual=False, sector="general")
    assert report["roic"].status == "annual_required"
    assert D(report["gross_margin"].value) == D(".375")
    assert sector_policy("保险业") == "financial"
    assert sector_policy("房地产业") == "real_estate"
    assert sector_policy("煤炭开采和洗选业") == "cyclical"
    assert calculate(CURRENT, PREVIOUS, annual=True, sector="financial")["roic"].status == (
        "financial_rules_pending"
    )
