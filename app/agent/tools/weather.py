from __future__ import annotations

from datetime import date, timedelta

from app.agent.tools.base import ToolError, ToolSpec, http
from app.agent.tools.geocode import geocode
from app.cache import cache
from app.config import settings

FORECAST_HORIZON_DAYS = 16


def _base() -> str:
    return ("https://customer-api.open-meteo.com" if settings.open_meteo_api_key
            else "https://api.open-meteo.com")


def get_weather(city: str, start_date: str, end_date: str) -> dict:
    try:
        start, end = date.fromisoformat(start_date), date.fromisoformat(end_date)
    except ValueError as e:
        raise ToolError(f"dates must be YYYY-MM-DD: {e}") from e
    if end < start:
        raise ToolError("end_date is before start_date")
    place = geocode(city)
    today = date.today()
    if start > today + timedelta(days=FORECAST_HORIZON_DAYS):
        return {"place": place["name"], "source": "unavailable",
                "note": f"No forecast: dates are more than {FORECAST_HORIZON_DAYS} days ahead. "
                        "Use typical seasonal weather and say so in the plan."}
    end = min(end, today + timedelta(days=FORECAST_HORIZON_DAYS))
    key = f"wx:{place['lat']:.2f}:{place['lon']:.2f}:{start}:{end}"
    hit = cache.get(key)
    if hit:
        return hit
    params = {"latitude": place["lat"], "longitude": place["lon"],
              "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max",
              "timezone": "auto", "start_date": start.isoformat(), "end_date": end.isoformat()}
    if settings.open_meteo_api_key:
        params["apikey"] = settings.open_meteo_api_key
    r = http().get(f"{_base()}/v1/forecast", params=params)
    r.raise_for_status()
    data = r.json()
    daily = data.get("daily")
    if not daily:
        return {"place": place["name"], "source": "unavailable",
                "note": "Forecast unavailable for these dates. Use seasonal weather and say so."}
    days = [{"date": d, "max_c": hi, "min_c": lo, "rain_pct": rp}
            for d, hi, lo, rp in zip(daily["time"], daily["temperature_2m_max"],
                                     daily["temperature_2m_min"],
                                     daily["precipitation_probability_max"])]
    out = {"place": place["name"], "source": "forecast", "days": days}
    cache.set(key, out, ttl=3 * 3600)
    return out


SPEC = ToolSpec(
    name="get_weather",
    description="Daily forecast (max/min °C, max rain probability %) for a city between two "
                "dates. Only available up to 16 days ahead; otherwise returns source=unavailable.",
    parameters={"type": "object", "properties": {
        "city": {"type": "string"},
        "start_date": {"type": "string", "description": "YYYY-MM-DD"},
        "end_date": {"type": "string", "description": "YYYY-MM-DD"}},
        "required": ["city", "start_date", "end_date"]},
    fn=get_weather,
)
