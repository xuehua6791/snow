"""Synthetic export-time research fixtures, not recommendations."""

from decimal import Decimal

import pytest
from app.services.selection import select_stocks


def fixture():
    row = {
        "security": "A",
        "score": 800,
        "quality_percentile": 70,
        "value_percentile": 80,
        "industry": "行业",
        "earnings_inputs": [{"parent_net_income_cny": v} for v in ("115", "200", "100")],
    }
    board = {"mode": "close", "period": "2026-09-30", "entries": [row], "id": "test"}
    catalog = [{"id": "A", "st": False, "rating_id": "r"}]
    views = {"/ratings/r": {"overall": 65, "risks": []}}
    for year in (2023, 2024, 2025):
        values = {"roe": ".10", "fcf": "1", "operating_cash_to_profit": "0.7"}
        views[f"/securities/A/metrics?period={year}-12-31"] = {
            "annual": True,
            "sector": "general",
            "metrics": {k: {"value": v, "status": "ok"} for k, v in values.items()},
        }
    prices = {"A": {"last": (Decimal("100"), "09:51:01"), "close": (Decimal("105"), "15:00:00")}}
    return board, catalog, views, prices, "morning"


def counts(args):
    return [g["matched"] for g in select_stocks(*args)["groups"]]


def test_selection_boundaries_and_independent_missing_data():
    args = fixture()
    board, _, views, prices, _ = args
    assert counts(args) == [1, 1, 1, 1]
    views.pop("/securities/A/metrics?period=2024-12-31")
    assert counts(args) == [0, 1, 1, 1]
    prices.clear()
    assert counts(args) == [0, 1, 1, 0]
    board["entries"][0]["earnings_inputs"][2]["parent_net_income_cny"] = "-1"
    assert counts(args) == [0, 1, 0, 0]


@pytest.mark.parametrize("risk", ["st", "veto", "intraday", "unscored"])
def test_exclusions_apply_to_all_horizons(risk):
    args = fixture()
    board, catalog, views, _, _ = args
    if risk == "st":
        catalog[0]["st"] = True
    if risk == "veto":
        views["/ratings/r"]["risks"].append({"severity": "veto"})
    if risk == "intraday":
        board["mode"] = "intraday"
    if risk == "unscored":
        board["entries"][0]["score"] = None
    assert counts(args) == [0, 0, 0, 0]


def test_diversification_and_order():
    args = fixture()
    board, catalog, *_ = args
    for i in range(8):
        board["entries"].append(
            dict(board["entries"][0], security=str(i), industry=str(i // 2), score=801 + i)
        )
        catalog.append({"id": str(i), "st": False})
    value = select_stocks(*args)["groups"][1]
    assert value["matched"] == 9
    assert [p["security"] for p in value["picks"]] == ["7", "5", "3", "1", "A"]


def test_no_nonpositive_cash_or_reversed_times():
    args = fixture()
    args[2]["/securities/A/metrics?period=2023-12-31"]["metrics"]["fcf"]["value"] = "0"
    args[3]["A"]["last"] = Decimal("100"), "16:00:00"
    assert counts(args) == [0, 1, 1, 0]
