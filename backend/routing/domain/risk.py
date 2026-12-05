"""Weather risk classification for a single checkpoint.

The thresholds and load rules are taken verbatim from the assessment brief:

| Condition | Low        | Moderate  | High      | Severe    | No Travel |
|-----------|------------|-----------|-----------|-----------|-----------|
| Wind      | <25 mph    | 25-34     | 35-44     | 45-54     | >=55 mph  |
| Rain      | <0.10 in/h | 0.10-0.25 | 0.25-0.50 | 0.50-1.00 | >1.00     |
| Snow      | <0.5 in/h  | 0.5-1.0   | 1.0-2.0   | 2.0-3.0   | >3.0      |

Boundary convention: every band includes its lower bound and excludes its upper
bound (so 0.25 in/h of rain is High, 35 mph of wind is High), except the last
band before No Travel for rain and snow, which is closed on the right because
the brief defines No Travel as strictly greater than (>1.00, >3.0).

Load rules (applied to wind only):
* wind >= 55 mph                       -> No Travel, any load
* 45 <= wind < 55 mph and load > 30,000 lb -> No Travel
* 35 <= wind < 45 mph and load > 40,000 lb -> Severe

The checkpoint level is the worst of the wind (after load rules), rain and snow
levels.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum


class RiskLevel(IntEnum):
    LOW = 0
    MODERATE = 1
    HIGH = 2
    SEVERE = 3
    NO_TRAVEL = 4

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def key(self) -> str:
        return self.name.lower()


_LABELS = {
    RiskLevel.LOW: "Low",
    RiskLevel.MODERATE: "Moderate",
    RiskLevel.HIGH: "High",
    RiskLevel.SEVERE: "Severe",
    RiskLevel.NO_TRAVEL: "No Travel",
}

# Upper bounds (exclusive) of Low, Moderate, High and Severe, in that order.
WIND_BOUNDS_MPH = (25.0, 35.0, 45.0, 55.0)
RAIN_BOUNDS_IN_HR = (0.10, 0.25, 0.50, 1.00)
SNOW_BOUNDS_IN_HR = (0.5, 1.0, 2.0, 3.0)

HEAVY_LOAD_NO_TRAVEL_LB = 30_000
HEAVY_LOAD_SEVERE_LB = 40_000


def _classify(
    value: float, bounds: tuple[float, float, float, float], *, last_closed: bool
) -> RiskLevel:
    low, moderate, high, severe = bounds
    if value < low:
        return RiskLevel.LOW
    if value < moderate:
        return RiskLevel.MODERATE
    if value < high:
        return RiskLevel.HIGH
    if value < severe or (last_closed and value == severe):
        return RiskLevel.SEVERE
    return RiskLevel.NO_TRAVEL


def classify_wind(wind_mph: float) -> RiskLevel:
    return _classify(wind_mph, WIND_BOUNDS_MPH, last_closed=False)


def classify_rain(rain_in_hr: float) -> RiskLevel:
    return _classify(rain_in_hr, RAIN_BOUNDS_IN_HR, last_closed=True)


def classify_snow(snow_in_hr: float) -> RiskLevel:
    return _classify(snow_in_hr, SNOW_BOUNDS_IN_HR, last_closed=True)


def classify_wind_with_load(wind_mph: float, load_lb: float) -> RiskLevel:
    """Wind level after applying the load-weight rules."""
    level = classify_wind(wind_mph)
    if level == RiskLevel.SEVERE and load_lb > HEAVY_LOAD_NO_TRAVEL_LB:
        return RiskLevel.NO_TRAVEL
    if level == RiskLevel.HIGH and load_lb > HEAVY_LOAD_SEVERE_LB:
        return RiskLevel.SEVERE
    return level


@dataclass(frozen=True)
class Conditions:
    """Weather at one place and time, in the units the rules use."""

    wind_mph: float
    rain_in_hr: float
    snow_in_hr: float
    gust_mph: float | None = None


@dataclass(frozen=True)
class RiskAssessment:
    level: RiskLevel
    wind: RiskLevel
    rain: RiskLevel
    snow: RiskLevel
    load_adjusted: bool

    @property
    def drivers(self) -> list[str]:
        """Conditions responsible for the overall level (empty when Low)."""
        if self.level == RiskLevel.LOW:
            return []
        return [
            name
            for name, lvl in (("wind", self.wind), ("rain", self.rain), ("snow", self.snow))
            if lvl == self.level
        ]


def assess(conditions: Conditions, load_lb: float) -> RiskAssessment:
    base_wind = classify_wind(conditions.wind_mph)
    wind = classify_wind_with_load(conditions.wind_mph, load_lb)
    rain = classify_rain(conditions.rain_in_hr)
    snow = classify_snow(conditions.snow_in_hr)
    return RiskAssessment(
        level=max(wind, rain, snow),
        wind=wind,
        rain=rain,
        snow=snow,
        load_adjusted=wind != base_wind,
    )
