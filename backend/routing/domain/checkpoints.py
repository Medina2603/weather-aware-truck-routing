"""Place weather checkpoints along a route and compute the truck's ETA at each one."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .route import Route

ALLOWED_INTERVALS_MILES = (10, 25, 50)


@dataclass(frozen=True)
class Checkpoint:
    index: int
    mile: float
    lat: float
    lon: float
    elapsed_seconds: float
    eta: datetime


def place_checkpoints(route: Route, interval_miles: float, departure: datetime) -> list[Checkpoint]:
    """Checkpoints at the origin, every `interval_miles`, and at the destination.

    The destination is always included so the last stretch of the trip is covered,
    even when the route length is not a multiple of the interval.
    """
    if interval_miles <= 0:
        raise ValueError("interval_miles must be positive")
    total = route.distance_miles
    miles = [0.0]
    m = interval_miles
    while m < total - 1e-6:
        miles.append(m)
        m += interval_miles
    miles.append(total)

    checkpoints = []
    for i, mile in enumerate(miles):
        lat, lon = route.position_at_mile(mile)
        elapsed = route.elapsed_at_mile(mile)
        checkpoints.append(
            Checkpoint(
                index=i,
                mile=mile,
                lat=lat,
                lon=lon,
                elapsed_seconds=elapsed,
                eta=departure + timedelta(seconds=elapsed),
            )
        )
    return checkpoints


def coverage_miles(miles: list[float]) -> list[float]:
    """Miles of road each checkpoint stands for.

    Each checkpoint represents the stretch from halfway to its previous checkpoint
    to halfway to its next one, so the coverages add up exactly to the route length.
    """
    n = len(miles)
    if n == 1:
        return [0.0]
    out = []
    for i in range(n):
        left = miles[i] if i == 0 else (miles[i - 1] + miles[i]) / 2
        right = miles[i] if i == n - 1 else (miles[i] + miles[i + 1]) / 2
        out.append(right - left)
    return out
