from datetime import UTC, datetime, timedelta

import pytest

from routing.domain.checkpoints import coverage_miles, place_checkpoints
from routing.domain.route import Route

DEPARTURE = datetime(2026, 12, 5, 8, 0, tzinfo=UTC)


def straight_route(miles: float, mph_by_stretch: list[tuple[float, float]]) -> Route:
    """Route along a meridian; mph_by_stretch = [(miles, speed), ...] for the time profile."""
    points, cum_m, cum_s = [(40.0, -100.0)], [0.0], [0.0]
    for stretch, mph in mph_by_stretch:
        cum_m.append(cum_m[-1] + stretch)
        cum_s.append(cum_s[-1] + stretch / mph * 3600)
        points.append((40.0 + cum_m[-1] / 69.0, -100.0))
    assert abs(cum_m[-1] - miles) < 1e-9
    return Route(points=points, cum_miles=cum_m, cum_seconds=cum_s, provider="test")


def test_checkpoints_every_interval_plus_destination():
    route = straight_route(60, [(60, 60)])
    cps = place_checkpoints(route, 25, DEPARTURE)
    assert [cp.mile for cp in cps] == [0, 25, 50, 60]
    assert cps[-1].eta == DEPARTURE + timedelta(hours=1)


def test_no_duplicate_destination_when_length_is_a_multiple():
    route = straight_route(50, [(50, 50)])
    assert [cp.mile for cp in place_checkpoints(route, 10, DEPARTURE)] == [0, 10, 20, 30, 40, 50]


def test_eta_follows_road_speeds_not_an_average():
    # 30 miles at 30 mph (1 h), then 60 miles at 60 mph (1 h)
    route = straight_route(90, [(30, 30), (60, 60)])
    cps = {cp.mile: cp for cp in place_checkpoints(route, 10, DEPARTURE)}
    assert cps[10].eta == DEPARTURE + timedelta(minutes=20)
    assert cps[30].eta == DEPARTURE + timedelta(hours=1)
    assert cps[60].eta == DEPARTURE + timedelta(minutes=90)


def test_checkpoint_positions_are_on_the_route():
    route = straight_route(69, [(69, 60)])
    cp = place_checkpoints(route, 25, DEPARTURE)[1]
    assert cp.lat == pytest.approx(40.0 + 25 / 69.0)
    assert cp.lon == pytest.approx(-100.0)


def test_coverage_splits_route_at_midpoints():
    cov = coverage_miles([0, 25, 50, 60])
    assert cov == [12.5, 25, 17.5, 5]
    assert sum(cov) == 60


def test_invalid_interval():
    with pytest.raises(ValueError):
        place_checkpoints(straight_route(10, [(10, 50)]), 0, DEPARTURE)
