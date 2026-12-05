"""Route-level risk summary and the recommendation ranking."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from .risk import RiskLevel

# Average risk is compared at this precision, so that float noise in an
# otherwise equal score cannot override the next criterion (travel time).
AVG_RISK_DECIMALS = 2


@dataclass(frozen=True)
class RiskSummary:
    miles_by_level: dict[RiskLevel, float]
    average_risk: float  # distance-weighted mean of the level scores 0 (Low) .. 4 (No Travel)
    max_level: RiskLevel

    @property
    def no_travel_miles(self) -> float:
        return self.miles_by_level[RiskLevel.NO_TRAVEL]

    @property
    def severe_miles(self) -> float:
        return self.miles_by_level[RiskLevel.SEVERE]

    @property
    def high_miles(self) -> float:
        return self.miles_by_level[RiskLevel.HIGH]


def summarize(levels: Sequence[RiskLevel], coverage: Sequence[float]) -> RiskSummary:
    if len(levels) != len(coverage) or not levels:
        raise ValueError("levels and coverage must be non-empty and the same length")
    miles = {level: 0.0 for level in RiskLevel}
    for level, covered in zip(levels, coverage, strict=True):
        miles[level] += covered
    total = sum(coverage)
    if total > 0:
        average = sum(int(lv) * c for lv, c in zip(levels, coverage, strict=True)) / total
    else:
        average = sum(int(lv) for lv in levels) / len(levels)
    return RiskSummary(miles_by_level=miles, average_risk=average, max_level=max(levels))


@dataclass(frozen=True)
class RankInput:
    route_id: str
    risk: RiskSummary
    duration_seconds: float


CRITERIA = (
    ("no_travel_miles", "fewer No Travel miles"),
    ("severe_miles", "fewer Severe miles"),
    ("high_miles", "fewer High miles"),
    ("average_risk", "lower average risk"),
    ("duration", "shorter travel time"),
)


def _key(item: RankInput) -> tuple[float, ...]:
    r = item.risk
    return (
        round(r.no_travel_miles, 1),
        round(r.severe_miles, 1),
        round(r.high_miles, 1),
        round(r.average_risk, AVG_RISK_DECIMALS),
        item.duration_seconds,
    )


def rank(items: Sequence[RankInput]) -> list[RankInput]:
    """Order routes best-first.

    The brief's order is: fewest Severe miles, fewest High miles, lowest average
    risk, shortest time. No Travel is strictly worse than Severe, so No Travel
    miles are compared first; otherwise a route with a No Travel stretch could be
    recommended over one with a short Severe stretch.
    """
    return sorted(items, key=_key)


def deciding_criterion(best: RankInput, other: RankInput) -> str | None:
    """Human-readable reason `best` beats `other` (first criterion that differs)."""
    for (_, label), a, b in zip(CRITERIA, _key(best), _key(other), strict=True):
        if a != b:
            return label
    return None
