import pytest

from routing.domain.risk import (
    Conditions,
    RiskLevel,
    assess,
    classify_rain,
    classify_snow,
    classify_wind,
    classify_wind_with_load,
)

L, M, H, S, N = (
    RiskLevel.LOW,
    RiskLevel.MODERATE,
    RiskLevel.HIGH,
    RiskLevel.SEVERE,
    RiskLevel.NO_TRAVEL,
)


@pytest.mark.parametrize(
    ("mph", "level"),
    [
        (0, L),
        (24.9, L),
        (25, M),
        (34, M),
        (34.9, M),
        (35, H),
        (44, H),
        (45, S),
        (54, S),
        (54.9, S),
        (55, N),
        (80, N),
    ],
)
def test_wind_thresholds(mph, level):
    assert classify_wind(mph) == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [
        (0, L),
        (0.09, L),
        (0.10, M),
        (0.24, M),
        (0.25, H),
        (0.49, H),
        (0.50, S),
        (1.00, S),
        (1.01, N),
    ],
)
def test_rain_thresholds(inches, level):
    assert classify_rain(inches) == level


@pytest.mark.parametrize(
    ("inches", "level"),
    [(0, L), (0.49, L), (0.5, M), (0.99, M), (1.0, H), (1.99, H), (2.0, S), (3.0, S), (3.01, N)],
)
def test_snow_thresholds(inches, level):
    assert classify_snow(inches) == level


@pytest.mark.parametrize(
    ("mph", "load", "level"),
    [
        (55, 0, N),  # >= 55 mph is No Travel for any load
        (60, 10_000, N),
        (45, 30_000, S),  # 45-54 mph needs > 30,000 lb to become No Travel
        (45, 30_001, N),
        (54, 45_000, N),
        (35, 40_000, H),  # 35-44 mph needs > 40,000 lb to become Severe
        (35, 40_001, S),
        (44, 80_000, S),
        (34, 80_000, M),  # below 35 mph the load does not matter
        (20, 80_000, L),
    ],
)
def test_load_rules(mph, load, level):
    assert classify_wind_with_load(mph, load) == level


def test_overall_level_is_worst_condition():
    result = assess(Conditions(wind_mph=30, rain_in_hr=0.3, snow_in_hr=0.0), load_lb=10_000)
    assert result.level == H
    assert result.drivers == ["rain"]
    assert not result.load_adjusted


def test_load_adjustment_is_reported():
    result = assess(Conditions(wind_mph=40, rain_in_hr=0.0, snow_in_hr=0.6), load_lb=42_000)
    assert result.level == S
    assert result.wind == S
    assert result.snow == M
    assert result.load_adjusted
    assert result.drivers == ["wind"]


def test_calm_weather_has_no_drivers():
    result = assess(Conditions(wind_mph=5, rain_in_hr=0, snow_in_hr=0), load_lb=40_000)
    assert result.level == L
    assert result.drivers == []
