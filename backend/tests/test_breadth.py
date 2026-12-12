from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from app.services.breadth import paired_earnings, prepare_profit, rank_rows, required_periods


def test_archived_earnings_require_same_quarter_periods_and_strict_disclosure():
    today = date(2026, 12, 11)
    period = date(2026, 9, 30)
    assert required_periods(period) == (period, date(2025, 12, 31), date(2025, 9, 30))
    identity = "SZ.000786"
    history = [
        SimpleNamespace(
            period=day,
            payload={
                "entries": {
                    identity: {"disclosed": "2026-12-10", "parent_net_income_cny": str(value)},
                }
            },
        )
        for day, value in zip(required_periods(period), (40, 100, 60), strict=True)
    ]
    assert paired_earnings(history, identity, today)[0] == Decimal(80)
    history[0].payload["entries"][identity]["disclosed"] = today.isoformat()
    assert paired_earnings(history, identity, today) == (None, [])
    assert paired_earnings(history[:2], identity, today) == (None, [])


def test_bulk_profit_rejects_ambiguous_and_labeled_future_source_rows():
    period = date(2026, 9, 30)
    base = {"股票代码": "000786", "公告日期": "2026-10-03", "净利润": 25}
    entries, rejected = prepare_profit(
        period,
        [
            base,
            base | {"净利润": 26},
            base | {"股票代码": "600206", "公告日期": "2026-09-30"},
            base | {"股票代码": "600103", "净利润": -1},
        ],
    )
    assert entries["SH.600103"]["parent_net_income_cny"] == "-1"
    assert "SZ.000786" not in entries
    assert rejected == {"ambiguous": 1, "invalid": 1}


def test_breadth_ranking_is_sector_relative_and_suppresses_tiny_groups():
    rows = [
        {"industry": "A", "security": f"S{i:02}", "pe_ttm": str(10 + i), "peer_percentile": 50}
        for i in range(10)
    ]
    rows.append({"industry": "B", "security": "S10", "pe_ttm": "5", "peer_percentile": 100})
    result = rank_rows(rows)
    assert len(result) == 10
    assert result[0]["security"] == "S00" and result[0]["score"] == 70
    assert result[-1]["score"] == 30


def test_research_priority_adjusts_extremes_without_breaking_genuine_ties():
    from app.services.research_board import prioritize

    def sample(symbol, size):
        return {
            "security": symbol,
            "rank": 9,
            "peer_count": size,
            "valuation_peers": size,
            "peer_percentile": 100,
            "low_pe_percentile": 100,
            "score": 100,
        }

    rows = [sample("A", 10), sample("C", 100), sample("B", 100)]
    result = prioritize(rows)
    assert [(row["security"], row["rank"], row["score"]) for row in result] == [
        ("B", 1, 995),
        ("C", 1, 995),
        ("A", 3, 950),
    ]
    assert all(row["score"] == 100 and row["rank"] == 9 for row in rows)


def test_research_priority_keeps_weights_and_identifies_weak_side():
    import pytest
    from app.services.research_board import midpoint, prioritize

    row = {
        "security": "A",
        "peer_count": 10,
        "valuation_peers": 10,
        "peer_percentile": 100,
        "low_pe_percentile": 0,
    }
    scored = prioritize([row])[0]
    assert scored["score"] == 590
    assert "市盈率相对较高" in scored["reason"]
    assert midpoint(50, 10) == 50
    with pytest.raises(ValueError):
        midpoint(100, 9)
