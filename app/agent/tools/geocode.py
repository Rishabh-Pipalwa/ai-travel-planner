from __future__ import annotations

from app.agent.tools.base import ToolError, http
from app.cache import cache
from app.config import settings


def _base() -> str:
    return ("https://customer-geocoding-api.open-meteo.com" if settings.open_meteo_api_key
            else "https://geocoding-api.open-meteo.com")


def geocode(place: str) -> dict:
    """Resolve a place name to coordinates. Cached for 30 days."""
    key = f"geo:{place.strip().lower()}"
    hit = cache.get(key)
    if hit:
        return hit
    params = {"name": place, "count": 1, "language": "en", "format": "json"}
    if settings.open_meteo_api_key:
        params["apikey"] = settings.open_meteo_api_key
    r = http().get(f"{_base()}/v1/search", params=params)
    r.raise_for_status()
    results = r.json().get("results") or []
    if not results:
        raise ToolError(f"Could not find a place called '{place}'. Check the spelling.")
    p = results[0]
    out = {"name": p["name"], "country": p.get("country", ""), "admin1": p.get("admin1", ""),
           "lat": p["latitude"], "lon": p["longitude"], "timezone": p.get("timezone", "UTC")}
    cache.set(key, out, ttl=30 * 24 * 3600)
    return out
