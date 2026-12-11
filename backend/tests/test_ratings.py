from datetime import date

from app.engines.rating import configured_rules, evaluate
from app.models import Observation
from app.services.financial import Metric
from app.services.ratings import ttm


def test_rating_reproducible_coverage_cannot_reward_missing_metrics():
    rules, _ = configured_rules()
    metrics = {
        key: Metric(str(high), "ratio", "ok")
        for group in rules["groups"].values()
        for key, (_, _, high) in group.items()
    }
    result = evaluate(metrics, "general", [])
    assert result == evaluate(metrics, "general", [])
    assert result["overall"] == 100
    absent = evaluate({key: item for key, item in metrics.items() if key != "roe"}, "general", [])
    assert absent["groups"]["quality"]["score"] == 84
    assert absent["groups"]["quality"]["coverage"] == 0.84
    absent = evaluate({key: item for key, item in metrics.items() if key != "pe"}, "general", [])
    assert absent["groups"]["valuation"]["score"] is None and absent["overall"] is None


def test_verified_risk_veto_and_unsupported_industry():
    rules, _ = configured_rules()
    metrics = {
        key: Metric(str(high), "ratio", "ok")
        for group in rules["groups"].values()
        for key, (_, _, high) in group.items()
    }
    veto = evaluate(metrics, "general", [{"code": "delisting_risk", "severity": "veto"}])
    assert veto["groups"]["quality"]["score"] == 100 and veto["overall"] is None
    assert veto["confidence"] == "veto"
    finance = evaluate(metrics, "financial", [])
    assert finance["overall"] is None and all(
        item["status"] == "sector_rules_unavailable" for item in finance["factors"]
    )


def test_ttm_requires_same_calendar_quarter_and_matching_period_types():
    recent = date(2025, 9, 30)
    previous = date(2024, 9, 30)
    annual = date(2024, 12, 31)

    def record(kind, amount):
        return Observation(period_kind=kind, values={"flow": {"value": amount}})

    statements = {
        recent: {"income": record("cumulative", "40")},
        previous: {"income": record("cumulative", "30")},
        annual: {"income": record("annual", "50")},
    }
    assert ttm(statements, recent, "income", "flow")[0] == 60
    statements[previous]["income"] = record("single_quarter", "30")
    assert ttm(statements, recent, "income", "flow") == (None, [])
