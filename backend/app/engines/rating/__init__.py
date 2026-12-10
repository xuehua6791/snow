"""Future V0.2 boundary; no scoring implementation is enabled in V0.1."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Protocol

from app.services.financial import Metric


@dataclass(frozen=True)
class RatingInput:
    security: str
    as_of: date
    industry: str | None
    rule_version: str
    metrics: dict[str, Metric]


@dataclass(frozen=True)
class RatingSnapshot:
    input: RatingInput
    quality_score: Decimal | None
    valuation_score: Decimal | None
    coverage: Decimal
    confidence: str
    explanations: tuple[str, ...]
    risk_warnings: tuple[str, ...]
    veto: bool


class RatingEngine(Protocol):
    def evaluate(self, data: RatingInput) -> RatingSnapshot: ...
