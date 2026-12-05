"""Regular grid of weather cells covering the corridor around the routes.

The heatmap is a lat/lon grid over the routes' bounding box. Only cells whose
centre lies within a buffer of some route are kept, so the forecast is spent on
the corridor and not on the whole box. The cell size grows with the trip so the
number of cells (and weather lookups) stays bounded.
"""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..domain.geo import LatLon, haversine_miles
from ..domain.route import Route

MAX_CELLS = 150
MIN_CELL_DEG = 0.1
PAD_DEG = 0.5


@dataclass(frozen=True)
class Grid:
    west: float
    south: float
    cell_deg: float
    cols: int
    rows: int
    cells: list[tuple[int, int]]  # (col, row) of the cells in the corridor; row 0 is the south edge

    def center(self, col: int, row: int) -> LatLon:
        return (self.south + (row + 0.5) * self.cell_deg, self.west + (col + 0.5) * self.cell_deg)

    @property
    def east(self) -> float:
        return self.west + self.cols * self.cell_deg

    @property
    def north(self) -> float:
        return self.south + self.rows * self.cell_deg


def _route_samples(routes: list[Route], step_miles: float) -> list[LatLon]:
    out = []
    for r in routes:
        n = max(2, int(r.distance_miles / step_miles) + 1)
        out.extend(r.position_at_mile(r.distance_miles * i / (n - 1)) for i in range(n))
    return out


def _corridor_cells(
    samples: list[LatLon],
    west: float,
    south: float,
    cell: float,
    cols: int,
    rows: int,
    buffer_miles: float,
) -> list[tuple[int, int]]:
    reach = math.ceil(buffer_miles / 69.0 / cell) + 1  # 1 degree of latitude ~ 69 miles
    candidates: set[tuple[int, int]] = set()
    for lat, lon in samples:
        c0 = int((lon - west) / cell)
        r0 = int((lat - south) / cell)
        for dc in range(-reach, reach + 1):
            for dr in range(-reach, reach + 1):
                c, r = c0 + dc, r0 + dr
                if 0 <= c < cols and 0 <= r < rows:
                    candidates.add((c, r))

    kept = []
    for c, r in sorted(candidates, key=lambda cr: (cr[1], cr[0])):
        center = (south + (r + 0.5) * cell, west + (c + 0.5) * cell)
        if any(
            abs(center[0] - s[0]) < 2 and haversine_miles(center, s) <= buffer_miles
            for s in samples
        ):
            kept.append((c, r))
    return kept


def build_grid(routes: list[Route]) -> Grid:
    lats = [p[0] for r in routes for p in r.points]
    lons = [p[1] for r in routes for p in r.points]
    south, north = min(lats) - PAD_DEG, max(lats) + PAD_DEG
    west, east = min(lons) - PAD_DEG, max(lons) + PAD_DEG
    longest = max(r.distance_miles for r in routes)

    cell = MIN_CELL_DEG
    while True:
        cols = max(1, math.ceil((east - west) / cell))
        rows = max(1, math.ceil((north - south) / cell))
        cell_miles = cell * 69.0
        buffer_miles = max(20.0, 1.5 * cell_miles)
        samples = _route_samples(routes, step_miles=max(2.0, min(cell_miles / 2, longest / 400)))
        cells = _corridor_cells(samples, west, south, cell, cols, rows, buffer_miles)
        if len(cells) <= MAX_CELLS:
            return Grid(west=west, south=south, cell_deg=cell, cols=cols, rows=rows, cells=cells)
        cell = round(cell * 1.25, 4)
