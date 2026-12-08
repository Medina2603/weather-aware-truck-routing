"""Hourly forecasts from Open-Meteo, cached per location and day window.

Units requested from the API match the risk rules directly: wind in mph,
rain and snowfall in inches. "Rain" is liquid precipitation (rain + showers);
snowfall is reported separately, so it is not double-counted.

Locations are snapped to a 0.05 degree grid (about 3.5 miles) before fetching.
That is finer than the weather models behind the API (3 km HRRR in the US,
up to 11 km elsewhere), and it lets nearby checkpoints of different routes and
repeated requests share one cached forecast.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta

from django.conf import settings
from django.core.cache import cache

from ..domain.geo import LatLon
from ..domain.risk import Conditions
from .http import UpstreamError, session

logger = logging.getLogger(__name__)

SNAP_DEG = 0.05
BATCH_SIZE = 100
HOURLY_VARS = ("wind_speed_10m", "wind_gusts_10m", "rain", "showers", "snowfall")


class WeatherQuotaError(UpstreamError):
    """Open-Meteo refused the request because this server's free quota is used up."""

    def __init__(self) -> None:
        super().__init__("weather", "the free Open-Meteo quota is exhausted for now")


class WeatherNeeded(UpstreamError):
    """The server cannot fetch these forecasts; the client may fetch and send them.

    Open-Meteo's free quota is per IP address, and cloud hosts share outgoing
    addresses with many other apps, so the server's quota can run out while
    every visitor's own browser still has plenty. The API then tells the browser
    exactly which points and days it needs (see `ClientWeather`).
    """

    def __init__(self, points: list[LatLon], first: date, last: date) -> None:
        super().__init__("weather", "forecasts must be fetched by the client")
        self.points = points
        self.first = first
        self.last = last


# Forecasts supplied by the client for the current request only. They are never
# written to the shared cache, so one client's data cannot affect another's plan.
_client_weather: ContextVar[dict[tuple[LatLon, date, date], HourlySeries] | None] = ContextVar(
    "client_weather", default=None
)


def series_from_client(first: date, values: dict[str, list[float]]) -> HourlySeries:
    return HourlySeries(
        start=datetime(first.year, first.month, first.day, tzinfo=UTC),
        wind_mph=values["wind_mph"],
        gust_mph=values["gust_mph"],
        rain_in=values["rain_in"],
        snow_in=values["snow_in"],
    )


@contextmanager
def client_weather(first: date, last: date, series: dict[LatLon, HourlySeries]):
    """Use forecasts sent by the client while planning one request."""
    token = _client_weather.set({(snap(p), first, last): s for p, s in series.items()})
    try:
        yield
    finally:
        _client_weather.reset(token)


def snap(point: LatLon) -> LatLon:
    lat, lon = point
    return (round(round(lat / SNAP_DEG) * SNAP_DEG, 4), round(round(lon / SNAP_DEG) * SNAP_DEG, 4))


def floor_hour(dt: datetime) -> datetime:
    return dt.astimezone(UTC).replace(minute=0, second=0, microsecond=0)


@dataclass(frozen=True)
class HourlySeries:
    """Hourly values starting at `start` (UTC, on the hour)."""

    start: datetime
    wind_mph: list[float]
    gust_mph: list[float]
    rain_in: list[float]  # liquid precipitation during the hour ending at each timestamp
    snow_in: list[float]  # snowfall during the hour ending at each timestamp

    def __len__(self) -> int:
        return len(self.wind_mph)

    def _offset_hours(self, when: datetime) -> float:
        return (when.astimezone(UTC) - self.start).total_seconds() / 3600

    def at(self, when: datetime) -> Conditions:
        """Conditions at `when`.

        Wind is instantaneous at each hour, so it is interpolated linearly.
        Precipitation is an amount over the preceding hour, so the hour that
        contains `when` is used as the rate in inches per hour.
        """
        offset = self._offset_hours(when)
        if offset < 0 or offset > len(self) - 1:
            raise ValueError(f"{when.isoformat()} is outside the forecast window")
        lo = math.floor(offset)
        hi = min(lo + 1, len(self) - 1)
        t = offset - lo
        bucket = min(math.ceil(offset), len(self) - 1)
        return Conditions(
            wind_mph=self.wind_mph[lo] + t * (self.wind_mph[hi] - self.wind_mph[lo]),
            gust_mph=self.gust_mph[lo] + t * (self.gust_mph[hi] - self.gust_mph[lo]),
            rain_in_hr=self.rain_in[bucket],
            snow_in_hr=self.snow_in[bucket],
        )

    def hour(self, index: int) -> Conditions:
        return Conditions(
            wind_mph=self.wind_mph[index],
            gust_mph=self.gust_mph[index],
            rain_in_hr=self.rain_in[index],
            snow_in_hr=self.snow_in[index],
        )

    def slice_from(self, when: datetime, hours: int) -> HourlySeries:
        start = int(round(self._offset_hours(floor_hour(when))))
        if start < 0 or start + hours > len(self):
            raise ValueError("requested hours are outside the forecast window")
        end = start + hours
        return HourlySeries(
            start=self.start + timedelta(hours=start),
            wind_mph=self.wind_mph[start:end],
            gust_mph=self.gust_mph[start:end],
            rain_in=self.rain_in[start:end],
            snow_in=self.snow_in[start:end],
        )


def _window(start: datetime, end: datetime) -> tuple[date, date]:
    """Whole UTC days covering [start, end] plus one spare hour, for cache reuse."""
    first = start.astimezone(UTC).date()
    last = (end.astimezone(UTC) + timedelta(hours=1)).date()
    return first, last


def _cache_key(point: LatLon, first: date, last: date) -> str:
    return f"wx:v1:{point[0]:.2f}:{point[1]:.2f}:{first.isoformat()}:{last.isoformat()}"


def _parse(payload: dict, first: date) -> HourlySeries:
    hourly = payload["hourly"]

    def clean(values: list[float | None]) -> list[float]:
        return [float(v) if v is not None else 0.0 for v in values]

    rain = clean(hourly["rain"])
    showers = clean(hourly["showers"])
    return HourlySeries(
        start=datetime(first.year, first.month, first.day, tzinfo=UTC),
        wind_mph=clean(hourly["wind_speed_10m"]),
        gust_mph=clean(hourly["wind_gusts_10m"]),
        rain_in=[round(r + s, 3) for r, s in zip(rain, showers, strict=True)],
        snow_in=clean(hourly["snowfall"]),
    )


def _fetch_batch(points: Sequence[LatLon], first: date, last: date) -> list[HourlySeries]:
    params = {
        "latitude": ",".join(f"{p[0]:.2f}" for p in points),
        "longitude": ",".join(f"{p[1]:.2f}" for p in points),
        "hourly": ",".join(HOURLY_VARS),
        "wind_speed_unit": "mph",
        "precipitation_unit": "inch",
        "timezone": "GMT",
        "start_date": first.isoformat(),
        "end_date": last.isoformat(),
    }
    if settings.OPEN_METEO_API_KEY:
        params["apikey"] = settings.OPEN_METEO_API_KEY
    started = time.monotonic()
    try:
        resp = session().get(settings.OPEN_METEO_URL, params=params, timeout=(5, 20))
    except Exception as exc:  # network errors, retries exhausted
        logger.warning(
            "Open-Meteo batch of %d failed after %.1fs: %r",
            len(points),
            time.monotonic() - started,
            exc,
        )
        raise UpstreamError(
            "weather", f"Open-Meteo request failed ({exc.__class__.__name__})"
        ) from exc
    if resp.status_code == 429:
        logger.warning("Open-Meteo 429: %s", resp.text[:300])
        raise WeatherQuotaError()
    if resp.status_code != 200:
        reason = resp.json().get("reason", resp.text[:200]) if resp.content else resp.status_code
        raise UpstreamError("weather", f"Open-Meteo returned {resp.status_code}: {reason}")
    logger.info("Open-Meteo batch of %d: %.1fs", len(points), time.monotonic() - started)
    data = resp.json()
    if isinstance(data, dict):
        data = [data]
    return [_parse(item, first) for item in data]


def hourly_forecasts(
    points: Sequence[LatLon], start: datetime, end: datetime
) -> list[HourlySeries]:
    """Forecast series covering [start, end] for each point (same order as `points`)."""
    first, last = _window(start, end)
    snapped = [snap(p) for p in points]
    unique = list(dict.fromkeys(snapped))

    keys = {p: _cache_key(p, first, last) for p in unique}
    cached = cache.get_many(list(keys.values()))
    found: dict[LatLon, HourlySeries] = {p: cached[k] for p, k in keys.items() if k in cached}
    supplied = _client_weather.get() or {}
    for p in unique:
        if p not in found and (p, first, last) in supplied:
            found[p] = supplied[(p, first, last)]
    missing = [p for p in unique if p not in found]

    batches = [missing[i : i + BATCH_SIZE] for i in range(0, len(missing), BATCH_SIZE)]
    if batches:
        try:
            with ThreadPoolExecutor(max_workers=min(4, len(batches))) as pool:
                results = list(pool.map(lambda b: _fetch_batch(b, first, last), batches))
        except WeatherQuotaError as exc:
            raise WeatherNeeded(missing, first, last) from exc
        fresh: dict[str, HourlySeries] = {}
        for batch, series_list in zip(batches, results, strict=True):
            if len(series_list) != len(batch):
                raise UpstreamError(
                    "weather", "Open-Meteo returned an unexpected number of locations"
                )
            for p, series in zip(batch, series_list, strict=True):
                found[p] = series
                fresh[keys[p]] = series
        cache.set_many(fresh, timeout=settings.WEATHER_CACHE_SECONDS)

    return [found[p] for p in snapped]
