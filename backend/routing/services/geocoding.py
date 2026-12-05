"""Place search through Photon (OpenStreetMap data, no API key)."""

from __future__ import annotations

from django.conf import settings
from django.core.cache import cache

from .http import UpstreamError, session


def _label(props: dict) -> str:
    parts = [props.get("name")]
    for key in ("city", "state", "country"):
        value = props.get(key)
        if value and value not in parts:
            parts.append(value)
    return ", ".join(p for p in parts if p)


def search_places(query: str, limit: int = 6) -> list[dict]:
    query = " ".join(query.split())
    key = f"geo:v1:{query.lower()}:{limit}"
    cached = cache.get(key)
    if cached is not None:
        return cached
    params = {"q": query, "limit": limit, "lang": "en"}
    try:
        resp = session().get(settings.PHOTON_URL, params=params, timeout=10)
        resp.raise_for_status()
    except Exception as exc:
        raise UpstreamError("geocoding", f"place search failed ({exc.__class__.__name__})") from exc
    results = []
    seen = set()
    for feature in resp.json().get("features", []):
        lon, lat = feature["geometry"]["coordinates"]
        label = _label(feature.get("properties", {}))
        if not label or label in seen:
            continue
        seen.add(label)
        results.append({"label": label, "lat": round(lat, 6), "lon": round(lon, 6)})
    cache.set(key, results, timeout=24 * 3600)
    return results
