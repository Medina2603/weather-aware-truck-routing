"""Guarantee three distinct route options.

Routing engines return "alternatives" only when they find reasonable ones; for
many long-haul trips they return one or two. To always offer three options we
route through a detour point placed perpendicular to the origin-destination
line (on both sides, at growing offsets) and keep a candidate only if it
mostly uses different roads from the routes already chosen and is not
unreasonably slow.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Callable

from django.conf import settings
from django.core.cache import cache

from ..domain.geo import LatLon, haversine_miles
from ..domain.route import Route
from .http import UpstreamError
from .routing_provider import osrm_routes, valhalla_routes

logger = logging.getLogger(__name__)

TARGET_ROUTES = 3
MAX_OVERLAP = 0.80  # reject candidates sharing more than 80% of their length with a kept route
MAX_SLOWDOWN = 1.6  # reject candidates more than 60% slower than the fastest route
DETOUR_OFFSETS = (0.15, -0.15, 0.30, -0.30)  # fraction of the straight-line distance
NEAR_MILES = 1.0
DETOUR_BUDGET_SECONDS = 25  # stop looking for extra routes after this, keep what we have
_CELL_DEG = 0.05


class _RouteIndex:
    """Spatial hash of points sampled along the routes already chosen."""

    def __init__(self) -> None:
        self.cells: dict[tuple[int, int], list[LatLon]] = {}

    def add(self, route: Route, step_miles: float = 0.5) -> None:
        mile = 0.0
        while mile <= route.distance_miles:
            p = route.position_at_mile(mile)
            self.cells.setdefault(self._cell(p), []).append(p)
            mile += step_miles

    @staticmethod
    def _cell(p: LatLon) -> tuple[int, int]:
        return math.floor(p[0] / _CELL_DEG), math.floor(p[1] / _CELL_DEG)

    def near(self, p: LatLon) -> bool:
        cy, cx = self._cell(p)
        for dy in (-1, 0, 1):
            for dx in (-1, 0, 1):
                for q in self.cells.get((cy + dy, cx + dx), ()):
                    if haversine_miles(p, q) <= NEAR_MILES:
                        return True
        return False


def overlap_fraction(candidate: Route, index: _RouteIndex, step_miles: float = 2.0) -> float:
    samples = max(2, int(candidate.distance_miles / step_miles))
    hits = sum(
        index.near(candidate.position_at_mile(candidate.distance_miles * i / (samples - 1)))
        for i in range(samples)
    )
    return hits / samples


def detour_points(origin: LatLon, destination: LatLon) -> list[LatLon]:
    """Points beside the midpoint of the straight line, at growing offsets."""
    mid_lat = (origin[0] + destination[0]) / 2
    mid_lon = (origin[1] + destination[1]) / 2
    kx = math.cos(math.radians(mid_lat))  # degrees of longitude are shorter away from the equator
    dx = (destination[1] - origin[1]) * kx
    dy = destination[0] - origin[0]
    length = math.hypot(dx, dy)
    if length == 0:
        return []
    nx, ny = -dy / length, dx / length  # unit normal, in "equal-distance" degrees
    return [(mid_lat + ny * f * length, mid_lon + nx * f * length / kx) for f in DETOUR_OFFSETS]


def _select(
    routes: list[Route],
    fetch_via: Callable[[LatLon], list[Route]],
    origin: LatLon,
    destination: LatLon,
) -> list[Route]:
    chosen: list[Route] = []
    index = _RouteIndex()

    def consider(route: Route) -> None:
        if len(chosen) >= TARGET_ROUTES:
            return
        fastest = min([r.duration_seconds for r in chosen] or [route.duration_seconds])
        if route.duration_seconds > MAX_SLOWDOWN * fastest:
            return
        if chosen and overlap_fraction(route, index) > MAX_OVERLAP:
            return
        chosen.append(route)
        index.add(route)

    for route in sorted(routes, key=lambda r: r.duration_seconds):
        consider(route)
    deadline = time.monotonic() + DETOUR_BUDGET_SECONDS
    for via in detour_points(origin, destination):
        if len(chosen) >= TARGET_ROUTES:
            break
        if time.monotonic() > deadline:
            logger.warning("detour time budget spent with %d route(s)", len(chosen))
            break
        try:
            candidates = fetch_via(via)
        except UpstreamError as exc:  # e.g. the detour point is far from any road
            logger.info("detour via %s skipped: %s", via, exc.message)
            continue
        for route in candidates:
            consider(route)
    return sorted(chosen, key=lambda r: r.duration_seconds)


def find_routes(origin: LatLon, destination: LatLon, load_lb: float) -> list[Route]:
    """Up to three distinct routes, fastest first. Cached per trip and weight class."""
    weight_class = int(load_lb // 5000)
    o, d = origin, destination
    key = f"routes:v1:{o[0]:.4f},{o[1]:.4f}:{d[0]:.4f},{d[1]:.4f}:{weight_class}"
    cached = cache.get(key)
    if cached is not None:
        return cached

    started = time.monotonic()
    valhalla_ok = True
    try:
        base = valhalla_routes(origin, destination, load_lb)
    except UpstreamError as exc:
        logger.warning("Valhalla failed, falling back to OSRM: %s", exc.message)
        valhalla_ok = False
        base = osrm_routes(origin, destination)

    def fetch_via(via: LatLon) -> list[Route]:
        # The public Valhalla server caps multi-stop requests at 1,500 km, so long
        # detours fall back to OSRM (with the truck speed cap applied there). If
        # Valhalla is down, detours go straight to OSRM instead of timing out again.
        crow_miles = haversine_miles(origin, via) + haversine_miles(via, destination)
        if not valhalla_ok or crow_miles > settings.VALHALLA_MAX_MULTISTOP_MILES:
            return osrm_routes(origin, destination, via=via)
        try:
            return valhalla_routes(origin, destination, load_lb, via=via)
        except UpstreamError as exc:
            logger.info("Valhalla detour failed (%s), trying OSRM", exc.message)
            return osrm_routes(origin, destination, via=via)

    routes = _select(base, fetch_via, origin, destination)
    logger.info(
        "routes: %d found in %.1fs (%s)",
        len(routes),
        time.monotonic() - started,
        ", ".join(r.provider for r in routes),
    )
    cache.set(key, routes, timeout=settings.ROUTE_CACHE_SECONDS)
    return routes
