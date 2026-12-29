"""Points of interest. Google Places (New) in production, Wikipedia geosearch as a dev fallback."""
from __future__ import annotations

from app.agent.tools.base import ToolSpec, http
from app.agent.tools.geocode import geocode
from app.cache import cache
from app.config import settings

_FIELDS = ("places.displayName,places.formattedAddress,places.location,places.rating,"
           "places.userRatingCount,places.types,places.priceLevel,places.primaryType")


def _google(city: str, query: str, limit: int) -> list[dict]:
    r = http().post("https://places.googleapis.com/v1/places:searchText",
                    headers={"X-Goog-Api-Key": settings.google_places_api_key,
                             "X-Goog-FieldMask": _FIELDS},
                    json={"textQuery": f"{query} in {city}", "maxResultCount": min(limit, 20),
                          "languageCode": "en"})
    r.raise_for_status()
    out = []
    for p in r.json().get("places", []):
        loc = p.get("location", {})
        out.append({"name": p.get("displayName", {}).get("text", ""),
                    "address": p.get("formattedAddress", ""),
                    "lat": loc.get("latitude"), "lon": loc.get("longitude"),
                    "rating": p.get("rating"), "reviews": p.get("userRatingCount"),
                    "category": p.get("primaryType", ""), "price_level": p.get("priceLevel")})
    return out


def _wikipedia(place: dict, limit: int) -> list[dict]:
    r = http().get("https://en.wikipedia.org/w/api.php",
                   params={"action": "query", "list": "geosearch",
                           "gscoord": f"{place['lat']}|{place['lon']}", "gsradius": 10000,
                           "gslimit": min(limit, 50), "format": "json"})
    r.raise_for_status()
    return [{"name": p["title"], "lat": p["lat"], "lon": p["lon"],
             "distance_km": round(p["dist"] / 1000, 1), "category": "wikipedia_article"}
            for p in r.json().get("query", {}).get("geosearch", [])]


def find_places(city: str, query: str = "tourist attractions", limit: int = 12) -> dict:
    place = geocode(city)
    key = f"poi:{place['lat']:.2f}:{place['lon']:.2f}:{query.lower()}:{limit}"
    hit = cache.get(key)
    if hit:
        return hit
    if settings.google_places_api_key:
        results, source = _google(place["name"], query, limit), "google_places"
    else:
        results, source = _wikipedia(place, limit), "wikipedia"
    out = {"place": place["name"], "source": source, "query": query, "results": results,
           "note": ("Wikipedia lists every nearby article, including schools and streets; "
                    "pick only genuine attractions." if source == "wikipedia" else None)}
    cache.set(key, out, ttl=24 * 3600)
    return out


SPEC = ToolSpec(
    name="find_places",
    description="Search points of interest in a city. Use query to target a need, e.g. "
                "'tourist attractions', 'street food', 'museums', 'budget hotels', 'sunset spots'. "
                "Returns coordinates, ratings and categories where available.",
    parameters={"type": "object", "properties": {
        "city": {"type": "string"},
        "query": {"type": "string", "description": "What to look for. Default: tourist attractions"},
        "limit": {"type": "integer", "minimum": 5, "maximum": 15}},
        "required": ["city"]},
    fn=find_places,
)
