from datetime import UTC, datetime

import pytest

from routing.domain.geo import decode_polyline, haversine_miles, simplify
from routing.services.alternatives import detour_points
from routing.services.weather import HourlySeries, snap


def test_haversine_one_degree_latitude():
    assert haversine_miles((40, -100), (41, -100)) == pytest.approx(69.09, abs=0.05)


def test_decode_polyline_precision_5():
    # Example from Google's polyline documentation
    pts = decode_polyline("_p~iF~ps|U_ulLnnqC_mqNvxq`@", precision=5)
    assert pts == [(38.5, -120.2), (40.7, -120.95), (43.252, -126.453)]


def test_simplify_drops_collinear_points():
    pts = [(0, 0), (0, 1), (0, 2), (1, 2)]
    assert simplify(pts, 0.01) == [0, 2, 3]


def test_snap_to_grid():
    assert snap((41.8781, -87.6298)) == (41.9, -87.65)


SERIES = HourlySeries(
    start=datetime(2026, 12, 5, 0, tzinfo=UTC),
    wind_mph=[10, 20, 30],
    gust_mph=[15, 25, 35],
    rain_in=[0.0, 0.2, 0.6],
    snow_in=[0.0, 0.0, 1.5],
)


def test_wind_is_interpolated_precip_uses_the_hour_containing_eta():
    c = SERIES.at(datetime(2026, 12, 5, 1, 30, tzinfo=UTC))
    assert c.wind_mph == pytest.approx(25)
    assert c.rain_in_hr == 0.6  # 01:30 falls in the hour ending at 02:00
    assert c.snow_in_hr == 1.5


def test_exact_hour_uses_that_hour():
    c = SERIES.at(datetime(2026, 12, 5, 1, 0, tzinfo=UTC))
    assert c.wind_mph == 20
    assert c.rain_in_hr == 0.2


def test_outside_window_raises():
    with pytest.raises(ValueError):
        SERIES.at(datetime(2026, 12, 5, 3, 0, tzinfo=UTC))


def test_detour_points_are_on_both_sides_of_the_line():
    pts = detour_points((40.0, -100.0), (40.0, -90.0))
    assert len(pts) == 4
    assert pts[0][0] > 40 > pts[1][0]  # north and south of an east-west trip
    assert all(abs(p[1] - (-95.0)) < 1e-9 for p in pts)
