"""Travel-time matrix between stops so day plans are geographically realistic (OSRM)."""
from __future__ import annotations

from app.agent.tools.base import ToolError, ToolSpec, http
from app.cache import cache
from app.config import settings


def travel_matrix(points: list[dict]) -> dict:
    if len(points) < 2:
        raise ToolError("need at least two points")
    if len(points) > 12:
        raise ToolError("at most 12 points per call")
    try:
        coords = ";".join(f"{float(p['lon'])},{float(p['lat'])}" for p in points)
    except (KeyError, TypeError, ValueError) as e:
        raise ToolError(f"each point needs numeric lat and lon: {e}") from e
    key = f"osrm:{coords}"
    hit = cache.get(key)
    if hit:
        return hit
    r = http().get(f"{settings.osrm_base_url}/table/v1/driving/{coords}",
                   params={"annotations": "duration,distance"})
    r.raise_for_status()
    data = r.json()
    if data.get("code") != "Ok":
        raise ToolError(f"routing failed: {data.get('message', data.get('code'))}")
    names = [str(p.get("name", i)) for i, p in enumerate(points)]
    pairs = []
    for i, row in enumerate(data["durations"]):
        for j, secs in enumerate(row):
            if i < j and secs is not None:
                pairs.append({"from": names[i], "to": names[j],
                              "minutes": round(secs / 60),
                              "km": round(data["distances"][i][j] / 1000, 1)})
    out = {"mode": "driving", "pairs": pairs}
    cache.set(key, out, ttl=7 * 24 * 3600)
    return out


SPEC = ToolSpec(
    name="travel_matrix",
    description="Driving time and distance between up to 12 named points (lat/lon). Use it to "
                "group nearby stops on the same day and order them sensibly.",
    parameters={"type": "object", "properties": {
        "points": {"type": "array", "minItems": 2, "maxItems": 12, "items": {
            "type": "object", "properties": {"name": {"type": "string"},
                                             "lat": {"type": "number"},
                                             "lon": {"type": "number"}},
            "required": ["name", "lat", "lon"]}}},
        "required": ["points"]},
    fn=travel_matrix,
)
