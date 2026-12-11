from app.services import explanations

SNAPSHOT = {
    "factors": [
        {"metric": "roe", "points": 70},
        {"metric": "roa", "points": 20},
        {"metric": "pe", "points": None},
    ],
    "as_of": "2026-12-11",
    "rules_version": "fixture",
    "overall": None,
    "confidence": "unscored",
    "risks": [{"code": "unverified", "severity": "notice"}],
}


def test_explanation_is_grounded_and_model_can_only_select_existing_fields(monkeypatch):
    monkeypatch.setattr(
        explanations, "run_local_model", lambda *_: {"highlights": ["roe"], "cautions": ["roa"]}
    )
    result = explanations.explain(SNAPSHOT, "fixture")
    assert result["generator"] == "local_model"
    assert result["highlights"][0]["points"] == 70
    assert result["unverified"] == ["pe"]
    assert result["assessment"] == "complete_evidence_first"
    assert result["risk_codes"] == ["unverified"]


def test_bad_local_model_outputs_fall_back(monkeypatch):
    monkeypatch.setattr(
        explanations, "run_local_model", lambda *_: {"highlights": ["invented"], "cautions": []}
    )
    result = explanations.explain(SNAPSHOT, "fixture")
    assert result["generator"] == "template"
    assert result["fallback_reason"] == "local_model_unavailable_or_invalid"
