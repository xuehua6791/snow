from datetime import date, datetime
from types import SimpleNamespace

from app.services.candidate_screen import screen_report


def test_screen_reports_market_denominator_and_excludes_after_cutoff():
    period = date(2026, 9, 30)
    members = SimpleNamespace(
        members=[
            {"security": f"SH.{code}", "name": code, "name_risk_warning": code == "600004"}
            for code in ("600000", "600001", "600002", "600003", "600004")
        ]
    )
    row = {
        "营业总收入-营业总收入": 100,
        "净利润-净利润": 10,
        "每股经营现金流量": 0.5,
        "净资产收益率": 10,
        "最新公告日期": "2026-10-31",
    }
    rows = [
        row | {"股票代码": "600000"},
        row | {"股票代码": "600001", "最新公告日期": "2026-12-11"},
        row | {"股票代码": "600002", "净利润-净利润": -5},
        row | {"股票代码": "874717"},
    ]
    result = screen_report(period, rows, members, datetime(2026, 12, 11, 1), "fixture")
    assert result["universe_size"] == 5 and result["outside_universe"] == 1
    assert result["covered"] == 2
    assert [item["security"] for item in result["candidates"]] == ["SH.600000"]
    assert result["excluded"] == {
        "disclosure_date_unavailable": 1,
        "non_positive_financial_inputs": 1,
        "missing_source_report": 1,
        "name_risk_warning": 1,
    }


def test_peer_comparison_requires_industry_sample_and_preserves_ties():
    from app.services.candidate_screen import ranked_candidates

    values = [
        {"security": f"SH.60000{i}", "industry": "fixture", "roe": str(i), "net_margin": str(i)}
        for i in range(10)
    ]
    values += [{"security": "SH.600010", "industry": None, "roe": "90", "net_margin": "90"}]
    ranked = ranked_candidates(values)
    assert ranked[0]["security"] == "SH.600009" and ranked[0]["peer_percentile"] == 100
    assert ranked[-1]["peer_percentile"] is None
