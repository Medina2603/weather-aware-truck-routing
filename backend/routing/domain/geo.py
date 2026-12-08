"""Small geometry helpers. Coordinates are (lat, lon) in degrees."""

from __future__ import annotations

import math
from bisect import bisect_right
from collections.abc import Sequence

EARTH_RADIUS_MILES = 3958.7613
METERS_PER_MILE = 1609.344

LatLon = tuple[float, float]


def haversine_miles(a: LatLon, b: LatLon) -> float:
    lat1, lon1 = map(math.radians, a)
    lat2, lon2 = map(math.radians, b)
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_MILES * math.asin(min(1.0, math.sqrt(h)))


def cumulative_miles(points: Sequence[LatLon]) -> list[float]:
    out = [0.0]
    for prev, cur in zip(points, points[1:], strict=False):
        out.append(out[-1] + haversine_miles(prev, cur))
    return out


def decode_polyline(encoded: str, precision: int = 6) -> list[LatLon]:
    """Decode a Google-style encoded polyline (Valhalla uses precision 6)."""
    factor = 10**precision
    coords: list[LatLon] = []
    index = lat = lon = 0
    length = len(encoded)
    while index < length:
        deltas = []
        for _ in range(2):
            shift = result = 0
            while True:
                byte = ord(encoded[index]) - 63
                index += 1
                result |= (byte & 0x1F) << shift
                shift += 5
                if byte < 0x20:
                    break
            deltas.append(~(result >> 1) if result & 1 else result >> 1)
        lat += deltas[0]
        lon += deltas[1]
        coords.append((lat / factor, lon / factor))
    return coords


def interpolate_along(values: Sequence[float], stations: Sequence[float], at: float) -> float:
    """Linear interpolation of `values` (defined at increasing `stations`) at `at`."""
    if at <= stations[0]:
        return values[0]
    if at >= stations[-1]:
        return values[-1]
    i = bisect_right(stations, at) - 1
    span = stations[i + 1] - stations[i]
    t = 0.0 if span == 0 else (at - stations[i]) / span
    return values[i] + t * (values[i + 1] - values[i])


def point_along(points: Sequence[LatLon], stations: Sequence[float], at: float) -> LatLon:
    if at <= stations[0]:
        return points[0]
    if at >= stations[-1]:
        return points[-1]
    i = bisect_right(stations, at) - 1
    span = stations[i + 1] - stations[i]
    t = 0.0 if span == 0 else (at - stations[i]) / span
    (lat1, lon1), (lat2, lon2) = points[i], points[i + 1]
    return lat1 + t * (lat2 - lat1), lon1 + t * (lon2 - lon1)


def simplify(points: Sequence[LatLon], tolerance_deg: float) -> list[int]:
    """Ramer-Douglas-Peucker. Returns the indices of the points to keep."""
    n = len(points)
    if n <= 2:
        return list(range(n))
    keep = [False] * n
    keep[0] = keep[-1] = True
    stack = [(0, n - 1)]
    tol2 = tolerance_deg * tolerance_deg
    while stack:
        start, end = stack.pop()
        (ay, ax), (by, bx) = points[start], points[end]
        dx, dy = bx - ax, by - ay
        seg2 = dx * dx + dy * dy
        best_i, best_d = -1, tol2
        for i in range(start + 1, end):
            py, px = points[i]
            if seg2 == 0:
                d = (px - ax) ** 2 + (py - ay) ** 2
            else:
                t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / seg2))
                d = (px - ax - t * dx) ** 2 + (py - ay - t * dy) ** 2
            if d > best_d:
                best_i, best_d = i, d
        if best_i != -1:
            keep[best_i] = True
            stack.append((start, best_i))
            stack.append((best_i, end))
    return [i for i, k in enumerate(keep) if k]
