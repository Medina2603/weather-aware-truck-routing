"""Route alternatives from Valhalla (truck profile), with OSRM as a fallback.

Valhalla's public server supports a `truck` costing model that honours the
vehicle's weight, which suits this app better than a car profile. It returns at
most a couple of alternatives, so when fewer than three distinct routes come back
we ask for detours through a point on either side of the direct line and keep
the ones that are genuinely different (see `alternatives.py`).
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

from django.conf import settings

from ..domain.geo import METERS_PER_MILE, LatLon, cumulative_miles, decode_polyline, haversine_miles
from ..domain.route import Route
from .http import UpstreamError, session

TRACTOR_TRAILER_TARE_LB = 35_000  # typical empty tractor + 53' dry van
# OSRM's public server only has a car profile; trucks are governed well below
# car speeds on interstates, so segment times are capped at this speed.
TRUCK_MAX_MPH = 65.0
ROUTING_TIMEOUT = (5, 15)  # seconds to connect, seconds to wait for the response
KG_PER_LB = 0.45359237


def gross_weight_tonnes(load_lb: float) -> float:
    return round((TRACTOR_TRAILER_TARE_LB + load_lb) * KG_PER_LB / 1000, 1)


def _main_roads(lengths: dict[str, float], limit: int = 2) -> list[str]:
    """Names of the roads that carry most of the distance, highways first."""

    def is_highway(name: str) -> bool:
        return name.startswith(("I ", "I-", "US ", "US-"))

    ranked = sorted(lengths.items(), key=lambda kv: (not is_highway(kv[0]), -kv[1]))
    return [name for name, _ in ranked[:limit]]


def _times_per_vertex(
    points: Sequence[LatLon], spans: Sequence[tuple[int, int, float]]
) -> list[float]:
    """Spread each (begin, end, seconds) span over its vertices by distance."""
    cum = [0.0] * len(points)
    for begin, end, seconds in spans:
        if end <= begin:
            continue
        seg = [haversine_miles(points[i], points[i + 1]) for i in range(begin, end)]
        total = sum(seg)
        base = cum[begin]
        acc = 0.0
        for k, d in enumerate(seg):
            acc += d
            share = acc / total if total > 0 else (k + 1) / len(seg)
            cum[begin + k + 1] = base + seconds * share
    for i in range(1, len(cum)):  # vertices outside any span keep the previous time
        cum[i] = max(cum[i], cum[i - 1])
    return cum


def _scaled_miles(points: Sequence[LatLon], reported_miles: float) -> list[float]:
    """Haversine stations rescaled so the total matches the provider's road distance."""
    cum = cumulative_miles(points)
    if cum[-1] > 0 and reported_miles > 0:
        k = reported_miles / cum[-1]
        cum = [c * k for c in cum]
    return cum


# --------------------------------------------------------------------------- Valhalla


def _parse_valhalla_trip(trip: dict) -> Route:
    points: list[LatLon] = []
    spans: list[tuple[int, int, float]] = []
    road_lengths: dict[str, float] = defaultdict(float)
    for leg in trip["legs"]:
        leg_points = decode_polyline(leg["shape"], precision=6)
        offset = len(points) - 1 if points else 0
        points.extend(leg_points[1:] if points else leg_points)
        for m in leg["maneuvers"]:
            spans.append(
                (m["begin_shape_index"] + offset, m["end_shape_index"] + offset, m["time"])
            )
            for name in m.get("street_names", [])[:1]:
                road_lengths[name] += m["length"]
    return Route(
        points=points,
        cum_miles=_scaled_miles(points, trip["summary"]["length"]),
        cum_seconds=_times_per_vertex(points, spans),
        provider="valhalla",
        via=_main_roads(road_lengths),
    )


def valhalla_routes(
    origin: LatLon,
    destination: LatLon,
    load_lb: float,
    *,
    via: LatLon | None = None,
    alternates: int = 2,
) -> list[Route]:
    locations = [{"lat": origin[0], "lon": origin[1]}]
    if via is not None:
        locations.append({"lat": via[0], "lon": via[1], "type": "through"})
    locations.append({"lat": destination[0], "lon": destination[1]})
    body = {
        "locations": locations,
        "costing": "truck",
        "costing_options": {"truck": {"weight": gross_weight_tonnes(load_lb)}},
        "units": "miles",
        "directions_type": "maneuvers",
    }
    if via is None and alternates:
        body["alternates"] = alternates
    try:
        resp = session().post(f"{settings.VALHALLA_URL}/route", json=body, timeout=ROUTING_TIMEOUT)
    except Exception as exc:
        raise UpstreamError(
            "routing", f"Valhalla request failed ({exc.__class__.__name__})"
        ) from exc
    data = resp.json() if resp.content else {}
    if resp.status_code != 200 or "trip" not in data:
        raise UpstreamError("routing", data.get("error") or f"Valhalla returned {resp.status_code}")
    trips = [data["trip"]] + [alt["trip"] for alt in data.get("alternates", [])]
    return [_parse_valhalla_trip(t) for t in trips]


# --------------------------------------------------------------------------- OSRM


def _parse_osrm_route(route: dict) -> Route:
    points: list[LatLon] = [(lat, lon) for lon, lat in route["geometry"]["coordinates"]]
    durations: list[float] = []
    road_lengths: dict[str, float] = defaultdict(float)
    for leg in route["legs"]:
        if durations:  # legs share their joining vertex
            durations.append(0.0)
        annotation = leg["annotation"]
        for seconds, meters in zip(annotation["duration"], annotation["distance"], strict=True):
            durations.append(max(seconds, meters / METERS_PER_MILE / TRUCK_MAX_MPH * 3600))
        for step in leg.get("steps", []):
            name = step.get("ref") or step.get("name")
            if name:
                road_lengths[name.split(";")[0]] += step["distance"] / METERS_PER_MILE
    cum_seconds = [0.0]
    for d in durations[: len(points) - 1]:
        cum_seconds.append(cum_seconds[-1] + d)
    cum_seconds.extend([cum_seconds[-1]] * (len(points) - len(cum_seconds)))
    return Route(
        points=points,
        cum_miles=_scaled_miles(points, route["distance"] / METERS_PER_MILE),
        cum_seconds=cum_seconds,
        provider="osrm",
        via=_main_roads(road_lengths),
    )


def osrm_routes(origin: LatLon, destination: LatLon, *, via: LatLon | None = None) -> list[Route]:
    coords = [origin] + ([via] if via else []) + [destination]
    path = ";".join(f"{lon:.6f},{lat:.6f}" for lat, lon in coords)
    params = {
        "overview": "full",
        "geometries": "geojson",
        "annotations": "duration,distance",
        "steps": "true",
        "alternatives": "false" if via else "3",
    }
    try:
        resp = session().get(
            f"{settings.OSRM_URL}/route/v1/driving/{path}", params=params, timeout=ROUTING_TIMEOUT
        )
    except Exception as exc:
        raise UpstreamError("routing", f"OSRM request failed ({exc.__class__.__name__})") from exc
    data = resp.json() if resp.content else {}
    if resp.status_code != 200 or data.get("code") != "Ok":
        raise UpstreamError("routing", data.get("message") or f"OSRM returned {resp.status_code}")
    return [_parse_osrm_route(r) for r in data["routes"]]
