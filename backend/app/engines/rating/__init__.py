"""Deterministic, auditable scoring with versioned and initially uncalibrated rules."""

import hashlib
import json
from decimal import Decimal
from functools import lru_cache

from app.core.config import ROOT
from app.services.financial import Metric

D = Decimal


@lru_cache
def configured_rules() -> tuple[dict, str]:
    payload = (ROOT / "configs" / "rating-v0.2.json").read_bytes()
    rules = json.loads(payload, parse_float=D)
    assert sum(rules[f"{group}_weight"] for group in ("quality", "valuation")) == 100
    for group, factors in rules["groups"].items():
        assert sum(weight for weight, _, _ in factors.values()) == rules[f"{group}_weight"]
        assert all(weight > 0 and low != high for weight, low, high in factors.values())
    return rules, hashlib.sha256(payload).hexdigest()


def evaluate(metrics: dict[str, Metric], sector: str, risks: list[dict]) -> dict:
    rules, digest = configured_rules()
    groups = {}
    details = []
    applicable = sector in rules["sectors"]
    for group, factors in rules["groups"].items():
        eligible_weight = 0
        weighted = D(0)
        for name, (weight, low, high) in factors.items():
            supplied = metrics.get(name)
            reason = supplied.status if supplied else "missing_input"
            points = None
            if not applicable:
                reason = "sector_rules_unavailable"
            elif supplied and supplied.status == "ok" and supplied.value is not None:
                value = D(supplied.value)
                points = max(D(0), min(D(1), (value - low) / (high - low))) * 100
                eligible_weight += weight
                weighted += points * weight
            details.append(
                {
                    "group": group,
                    "metric": name,
                    "weight": weight,
                    "zero_point_at": str(low),
                    "full_points_at": str(high),
                    "input": supplied.value if supplied else None,
                    "unit": supplied.unit if supplied else None,
                    "points": float(round(points, 2)) if points is not None else None,
                    "status": reason,
                }
            )
        coverage = D(eligible_weight) / rules[f"{group}_weight"]
        # Missing factors contribute no points. The original denominator never shrinks.
        score = weighted / rules[f"{group}_weight"] if coverage >= rules["minimum_coverage"] else None
        groups[group] = {
            "score": float(round(score, 2)) if score is not None else None,
            "coverage": float(coverage),
            "status": "scored" if score is not None else "insufficient_coverage",
        }
    veto = any(risk["severity"] == "veto" for risk in risks)
    ready = all(group["score"] is not None for group in groups.values())
    combined = (
        sum(group["score"] * rules[f"{name}_weight"] / 100 for name, group in groups.items())
        if ready and not veto
        else None
    )
    confidence = "unscored"
    if ready:
        high = all(
            D(str(group["coverage"])) >= rules["minimum_high_confidence_coverage"]
            for group in groups.values()
        )
        confidence = "high_coverage" if high and not risks else "provisional"
    if veto:
        confidence = "veto"
    return {
        "rules_version": rules["version"],
        "rules_sha256": digest,
        "sector": sector,
        "groups": groups,
        "overall": round(combined, 2) if combined is not None else None,
        "confidence": confidence,
        "risks": risks,
        "factors": details,
    }
