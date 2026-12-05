"""Provider-independent representation of a driven route."""

from __future__ import annotations

from dataclasses import dataclass, field

from .geo import LatLon, interpolate_along, point_along


@dataclass
class Route:
    """A route polyline with the distance and elapsed driving time at every vertex.

    `cum_miles[i]` and `cum_seconds[i]` are measured from the origin to `points[i]`.
    Elapsed time comes from the routing provider (per maneuver or per segment), so
    the ETA at any point reflects the road speeds along the way, not an average.
    """

    points: list[LatLon]
    cum_miles: list[float]
    cum_seconds: list[float]
    provider: str
    via: list[str] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not (len(self.points) == len(self.cum_miles) == len(self.cum_seconds) >= 2):
            raise ValueError("route needs >= 2 points with matching distance/time arrays")

    @property
    def distance_miles(self) -> float:
        return self.cum_miles[-1]

    @property
    def duration_seconds(self) -> float:
        return self.cum_seconds[-1]

    def position_at_mile(self, mile: float) -> LatLon:
        return point_along(self.points, self.cum_miles, mile)

    def elapsed_at_mile(self, mile: float) -> float:
        return interpolate_along(self.cum_seconds, self.cum_miles, mile)
