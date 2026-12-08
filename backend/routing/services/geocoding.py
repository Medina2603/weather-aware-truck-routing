"""Place search: Open-Meteo's geocoder first, Photon (OpenStreetMap) as a fallback.

Both are free and need no key. Open-Meteo is fast and reliable but only knows
populated places, which covers most trip endpoints; when it finds nothing (an
address or a point of interest) or fails, Photon is tried.
"""

from __future__ import annotations

import logging

from django.conf import settings
from django.core.cache import cache

from .http import UpstreamError, session

logger = logging.getLogger(__name__)


def _join(*parts: str | None) -> str:
    out: list[str] = []
    for p in parts:
        if p and p not in out:
            out.append(p)
    return ", ".join(out)


def _photon(query: str, limit: int) -> list[dict]:
    params = {"q": query, "limit": limit, "lang": "en"}
    resp = session().get(settings.PHOTON_URL, params=params, timeout=4)
    resp.raise_for_status()
    results = []
    for feature in resp.json().get("features", []):
        lon, lat = feature["geometry"]["coordinates"]
        p = feature.get("properties", {})
        label = _join(p.get("name"), p.get("city"), p.get("state"), p.get("country"))
        if label:
            results.append({"label": label, "lat": round(lat, 6), "lon": round(lon, 6)})
    return results


def _open_meteo(query: str, limit: int) -> list[dict]:
    params = {"name": query, "count": limit, "language": "en", "format": "json"}
    resp = session().get(settings.OPEN_METEO_GEOCODING_URL, params=params, timeout=6)
    resp.raise_for_status()
    return [
        {
            "label": _join(r.get("name"), r.get("admin1"), r.get("country")),
            "lat": round(r["latitude"], 6),
            "lon": round(r["longitude"], 6),
        }
        for r in resp.json().get("results", [])
    ]


def _dedupe(results: list[dict]) -> list[dict]:
    seen: set[str] = set()
    out = []
    for r in results:
        if r["label"] not in seen:
            seen.add(r["label"])
            out.append(r)
    return out


def search_places(query: str, limit: int = 6) -> list[dict]:
    query = " ".join(query.split())
    key = f"geo:v2:{query.lower()}:{limit}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    results: list[dict] | None = None
    for name, provider in (("Open-Meteo", _open_meteo), ("Photon", _photon)):
        try:
            found = _dedupe(provider(query, limit))
        except Exception as exc:
            logger.warning("%s geocoding failed: %s", name, exc.__class__.__name__)
            continue
        results = found
        if found:
            break
    if results is None:
        raise UpstreamError("geocoding", "place search failed")
    cache.set(key, results, timeout=24 * 3600)
    return results
