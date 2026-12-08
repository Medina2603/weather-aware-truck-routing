"""API tests with the third-party services replaced by fakes."""

from datetime import UTC, date, datetime, timedelta

import pytest
from rest_framework.test import APIClient

from routing.domain.route import Route
from routing.services import planner
from routing.services.http import UpstreamError
from routing.services.weather import HourlySeries, floor_hour


def make_route(lon: float, hours: float) -> Route:
    """A 138-mile north-south route along `lon`."""
    points = [(40.0, lon), (41.0, lon), (42.0, lon)]
    return Route(
        points=points,
        cum_miles=[0.0, 69.0, 138.0],
        cum_seconds=[0.0, hours * 1800, hours * 3600],
        provider="test",
        via=["I 99"],
    )


@pytest.fixture
def fake_upstream(monkeypatch):
    # Route A is fastest but windy (40 mph); B is calm; C is calm but slowest.
    routes = [make_route(-100.0, 2.0), make_route(-98.0, 2.5), make_route(-96.0, 3.0)]
    monkeypatch.setattr(planner, "find_routes", lambda o, d, load: routes)

    def forecasts(points, start, end):
        hours = int((end - start).total_seconds() // 3600) + 3
        out = []
        for _lat, lon in points:
            wind = 40.0 if abs(lon + 100.0) < 0.5 else 5.0
            out.append(
                HourlySeries(
                    floor_hour(start), [wind] * hours, [wind] * hours, [0.0] * hours, [0.0] * hours
                )
            )
        return out

    monkeypatch.setattr(planner, "hourly_forecasts", forecasts)


def payload(**overrides):
    body = {
        "origin": {"lat": 40.0, "lon": -98.0, "label": "A"},
        "destination": {"lat": 42.0, "lon": -98.0, "label": "B"},
        "departure": (datetime.now(UTC) + timedelta(hours=2)).isoformat(),
        "load_lb": 42_000,
        "interval_miles": 25,
    }
    body.update(overrides)
    return body


def test_plan_recommends_the_calm_route(fake_upstream):
    resp = APIClient().post("/api/plan/", payload(), format="json")
    assert resp.status_code == 200, resp.content
    data = resp.json()

    assert [r["id"] for r in data["routes"]] == ["A", "B", "C"]
    assert data["recommendation"]["route_id"] == "B"
    reasons = {r["versus"]: r["criterion"] for r in data["recommendation"]["reasons"]}
    assert reasons == {"A": "fewer Severe miles", "C": "shorter travel time"}

    a = data["routes"][0]
    # 40 mph is High, but > 40,000 lb makes it Severe on every mile of route A
    assert a["risk"]["max_level"] == "severe"
    assert a["risk"]["miles_by_level"]["severe"] == 138.0
    assert [cp["mile"] for cp in a["checkpoints"]] == [0, 25, 50, 75, 100, 125, 138]
    assert a["checkpoints"][0]["risk"]["load_adjusted"] is True

    heat = data["heatmap"]
    assert len(heat["hours"]) == 49
    assert len(heat["hours"][0]["risk"]) == len(heat["cells"])


def test_light_load_keeps_route_a_high_not_severe(fake_upstream):
    resp = APIClient().post("/api/plan/", payload(load_lb=20_000), format="json")
    a = resp.json()["routes"][0]
    assert a["risk"]["max_level"] == "high"


@pytest.mark.parametrize(
    ("override", "field"),
    [
        ({"interval_miles": 30}, "interval_miles"),
        ({"load_lb": -1}, "load_lb"),
        ({"departure": (datetime.now(UTC) - timedelta(days=1)).isoformat()}, "departure"),
        ({"departure": (datetime.now(UTC) + timedelta(days=10)).isoformat()}, "departure"),
    ],
)
def test_validation_errors(override, field):
    resp = APIClient().post("/api/plan/", payload(**override), format="json")
    assert resp.status_code == 400
    assert field in resp.json()


def test_same_origin_and_destination_rejected():
    body = payload(destination={"lat": 40.0, "lon": -98.0})
    assert APIClient().post("/api/plan/", body, format="json").status_code == 400


def test_upstream_failure_is_a_502(monkeypatch):
    def boom(*args):
        raise UpstreamError("routing", "no route found")

    monkeypatch.setattr(planner, "find_routes", boom)
    resp = APIClient().post("/api/plan/", payload(), format="json")
    assert resp.status_code == 502
    assert "routing" in resp.json()["detail"]


def test_client_supplied_weather_when_server_quota_is_exhausted(monkeypatch):
    """Server quota gone -> 409 with the points to fetch -> client sends them -> plan."""
    from routing.services import weather

    routes = [make_route(-100.0, 2.0), make_route(-98.0, 2.5), make_route(-96.0, 3.0)]
    monkeypatch.setattr(planner, "find_routes", lambda o, d, load: routes)
    # Use the real hourly_forecasts, with Open-Meteo refusing every batch.
    monkeypatch.setattr(planner, "hourly_forecasts", weather.hourly_forecasts)

    def quota(*args):
        raise weather.WeatherQuotaError()

    monkeypatch.setattr(weather, "_fetch_batch", quota)
    client = APIClient()

    first = client.post("/api/plan/", payload(), format="json")
    assert first.status_code == 409
    req = first.json()["weather_request"]
    assert req["points"]

    days = (date.fromisoformat(req["last_date"]) - date.fromisoformat(req["first_date"])).days + 1
    hours = days * 24

    def series(lon):
        wind = 50.0 if abs(lon + 100.0) < 0.5 else 5.0  # route A: Severe wind
        return {
            "wind_mph": [wind] * hours,
            "gust_mph": [wind] * hours,
            "rain_in": [0.0] * hours,
            "snow_in": [0.0] * hours,
        }

    body = payload(
        weather={
            "first_date": req["first_date"],
            "last_date": req["last_date"],
            "points": [{"lat": lat, "lon": lon, **series(lon)} for lat, lon in req["points"]],
        }
    )
    second = client.post("/api/plan/", body, format="json")
    assert second.status_code == 200, second.content
    data = second.json()
    assert data["routes"][0]["risk"]["max_level"] == "no_travel"  # 50 mph and > 30,000 lb
    assert data["recommendation"]["route_id"] == "B"


def test_client_weather_with_wrong_length_is_rejected(fake_upstream):
    body = payload(
        weather={
            "first_date": "2026-12-05",
            "last_date": "2026-12-06",
            "points": [
                {
                    "lat": 40,
                    "lon": -98,
                    "wind_mph": [1.0],
                    "gust_mph": [1.0],
                    "rain_in": [0.0],
                    "snow_in": [0.0],
                }
            ],
        }
    )
    assert APIClient().post("/api/plan/", body, format="json").status_code == 400
