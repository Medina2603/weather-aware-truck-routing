"""Builds a trip plan: routes, checkpoints with weather and risk, ranking, heatmap."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from datetime import datetime, timedelta

from ..domain.checkpoints import Checkpoint, coverage_miles, place_checkpoints
from ..domain.geo import LatLon, simplify
from ..domain.risk import RiskAssessment, RiskLevel, assess
from ..domain.route import Route
from ..domain.scoring import RankInput, RiskSummary, deciding_criterion, rank, summarize
from .alternatives import find_routes
from .corridor import build_grid
from .weather import HourlySeries, floor_hour, hourly_forecasts

logger = logging.getLogger(__name__)

HEATMAP_HOURS = 49  # forecast hours 0..48 after departure
GEOMETRY_TOLERANCE_DEG = 0.0008  # ~ 90 m; keeps the map light without visible loss
ROUTE_IDS = "ABC"


@dataclass(frozen=True)
class TripRequest:
    origin: LatLon
    destination: LatLon
    departure: datetime  # timezone-aware
    load_lb: float
    interval_miles: int


@dataclass
class _EvaluatedRoute:
    id: str
    route: Route
    checkpoints: list[Checkpoint]
    weather: list
    risks: list[RiskAssessment]
    coverage: list[float]
    summary: RiskSummary


def _r(x: float, nd: int = 2) -> float:
    return round(x, nd)


def _geometry(route: Route) -> tuple[list[list[float]], list[float], list[float]]:
    keep = simplify(route.points, GEOMETRY_TOLERANCE_DEG)
    coords = [[_r(route.points[i][1], 5), _r(route.points[i][0], 5)] for i in keep]
    return coords, [route.cum_miles[i] for i in keep], [route.cum_seconds[i] for i in keep]


def _slice(coords: list[list[float]], miles: list[float], a: float, b: float, route: Route) -> list:
    """Sub-polyline of the (simplified) geometry between mile a and mile b."""
    start = route.position_at_mile(a)
    end = route.position_at_mile(b)
    inner = [c for c, m in zip(coords, miles, strict=True) if a < m < b]
    return [[_r(start[1], 5), _r(start[0], 5)], *inner, [_r(end[1], 5), _r(end[0], 5)]]


def _risk_segments(ev: _EvaluatedRoute, coords: list, miles: list[float]) -> list[dict]:
    """Stretches of the route coloured by the level of the checkpoint covering them."""
    cps = ev.checkpoints
    bounds = []
    for i, cp in enumerate(cps):
        a = cp.mile if i == 0 else (cps[i - 1].mile + cp.mile) / 2
        b = cp.mile if i == len(cps) - 1 else (cp.mile + cps[i + 1].mile) / 2
        if b > a:
            bounds.append([a, b, ev.risks[i].level])
    merged: list[list] = []
    for a, b, level in bounds:
        if merged and merged[-1][2] == level:
            merged[-1][1] = b
        else:
            merged.append([a, b, level])
    return [
        {
            "level": level.key,
            "from_mile": _r(a, 1),
            "to_mile": _r(b, 1),
            "coordinates": _slice(coords, miles, a, b, ev.route),
        }
        for a, b, level in merged
    ]


def _checkpoint_json(cp: Checkpoint, wx, risk: RiskAssessment, covered: float) -> dict:
    return {
        "index": cp.index,
        "mile": _r(cp.mile, 1),
        "lat": _r(cp.lat, 5),
        "lon": _r(cp.lon, 5),
        "eta": cp.eta.isoformat(),
        "elapsed_seconds": round(cp.elapsed_seconds),
        "covers_miles": _r(covered, 1),
        "weather": {
            "wind_mph": _r(wx.wind_mph, 1),
            "gust_mph": _r(wx.gust_mph, 1),
            "rain_in_hr": _r(wx.rain_in_hr, 3),
            "snow_in_hr": _r(wx.snow_in_hr, 3),
        },
        "risk": {
            "level": risk.level.key,
            "wind": risk.wind.key,
            "rain": risk.rain.key,
            "snow": risk.snow.key,
            "load_adjusted": risk.load_adjusted,
            "drivers": risk.drivers,
        },
    }


def _route_json(
    ev: _EvaluatedRoute, departure: datetime, rank_position: int, recommended: bool
) -> dict:
    coords, miles, seconds = _geometry(ev.route)
    s = ev.summary
    return {
        "id": ev.id,
        "name": f"Route {ev.id}",
        "via": ev.route.via,
        "provider": ev.route.provider,
        "rank": rank_position,
        "recommended": recommended,
        "distance_miles": _r(ev.route.distance_miles, 1),
        "duration_seconds": round(ev.route.duration_seconds),
        "departure": departure.isoformat(),
        "arrival": (departure + timedelta(seconds=ev.route.duration_seconds)).isoformat(),
        "risk": {
            "max_level": s.max_level.key,
            "average": _r(s.average_risk, 2),
            "miles_by_level": {lv.key: _r(m, 1) for lv, m in s.miles_by_level.items()},
        },
        "geometry": {"coordinates": coords, "elapsed_seconds": [round(t) for t in seconds]},
        "risk_segments": _risk_segments(ev, coords, miles),
        "checkpoints": [
            _checkpoint_json(cp, wx, risk, cov)
            for cp, wx, risk, cov in zip(
                ev.checkpoints, ev.weather, ev.risks, ev.coverage, strict=True
            )
        ],
    }


def _heatmap_json(grid, series: list[HourlySeries], start: datetime, load_lb: float) -> dict:
    sliced = [s.slice_from(start, HEATMAP_HOURS) for s in series]
    hours = []
    for h in range(HEATMAP_HOURS):
        conditions = [s.hour(h) for s in sliced]
        hours.append(
            {
                "time": (start + timedelta(hours=h)).isoformat(),
                "risk": [int(assess(c, load_lb).level) for c in conditions],
                "wind_mph": [_r(c.wind_mph, 1) for c in conditions],
                "rain_in_hr": [_r(c.rain_in_hr, 3) for c in conditions],
                "snow_in_hr": [_r(c.snow_in_hr, 3) for c in conditions],
            }
        )
    return {
        "start": start.isoformat(),
        "grid": {
            "west": _r(grid.west, 4),
            "south": _r(grid.south, 4),
            "east": _r(grid.east, 4),
            "north": _r(grid.north, 4),
            "cell_deg": grid.cell_deg,
            "cols": grid.cols,
            "rows": grid.rows,
        },
        "cells": [[c, r] for c, r in grid.cells],
        "hours": hours,
    }


def _recommendation(ranked: list[RankInput]) -> dict:
    best = ranked[0]
    reasons = []
    for other in ranked[1:]:
        reasons.append({"versus": other.route_id, "criterion": deciding_criterion(best, other)})
    warning = None
    if best.risk.no_travel_miles > 0:
        warning = "Every route crosses No Travel conditions. Consider delaying departure."
    elif best.risk.severe_miles > 0:
        warning = (
            "Every route crosses Severe conditions. Drive with extreme caution or delay departure."
        )
    return {"route_id": best.route_id, "reasons": reasons, "warning": warning}


def plan_trip(req: TripRequest) -> dict:
    routes = find_routes(req.origin, req.destination, req.load_lb)
    departure = req.departure
    checkpoints = [place_checkpoints(r, req.interval_miles, departure) for r in routes]
    t0 = time.monotonic()
    grid = build_grid(routes)
    logger.info("grid: %d cells in %.1fs", len(grid.cells), time.monotonic() - t0)
    cell_points = [grid.center(c, r) for c, r in grid.cells]

    heat_start = floor_hour(departure)
    longest = max(r.duration_seconds for r in routes)
    window_end = max(
        heat_start + timedelta(hours=HEATMAP_HOURS), departure + timedelta(seconds=longest)
    )
    cp_points = [(cp.lat, cp.lon) for cps in checkpoints for cp in cps]
    t0 = time.monotonic()
    series = hourly_forecasts(cp_points + cell_points, heat_start, window_end)
    logger.info(
        "weather: %d points in %.1fs", len(cp_points) + len(cell_points), time.monotonic() - t0
    )
    cp_series, cell_series = series[: len(cp_points)], series[len(cp_points) :]

    evaluated: list[_EvaluatedRoute] = []
    k = 0
    for i, (route, cps) in enumerate(zip(routes, checkpoints, strict=True)):
        wx = [cp_series[k + j].at(cp.eta) for j, cp in enumerate(cps)]
        k += len(cps)
        risks = [assess(w, req.load_lb) for w in wx]
        coverage = coverage_miles([cp.mile for cp in cps])
        summary = summarize([r.level for r in risks], coverage)
        evaluated.append(_EvaluatedRoute(ROUTE_IDS[i], route, cps, wx, risks, coverage, summary))

    ranked = rank([RankInput(ev.id, ev.summary, ev.route.duration_seconds) for ev in evaluated])
    position = {item.route_id: n + 1 for n, item in enumerate(ranked)}
    best_id = ranked[0].route_id

    return {
        "request": {
            "origin": {"lat": req.origin[0], "lon": req.origin[1]},
            "destination": {"lat": req.destination[0], "lon": req.destination[1]},
            "departure": departure.isoformat(),
            "load_lb": req.load_lb,
            "interval_miles": req.interval_miles,
        },
        "risk_levels": [{"key": lv.key, "label": lv.label, "score": int(lv)} for lv in RiskLevel],
        "recommendation": _recommendation(ranked),
        "routes": [
            _route_json(ev, departure, position[ev.id], ev.id == best_id) for ev in evaluated
        ],
        "heatmap": _heatmap_json(grid, cell_series, heat_start, req.load_lb),
    }
