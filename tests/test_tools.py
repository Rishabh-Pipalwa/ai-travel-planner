from datetime import date, timedelta

import pytest

from app.agent.tools import ToolError
from app.agent.tools.currency import convert_currency
from app.agent.tools.distance import travel_matrix
from app.agent.tools.geocode import geocode
from app.agent.tools.places import find_places
from app.agent.tools.weather import get_weather
from tests.fixtures import FORECAST, GEOCODE_UDAIPUR, WIKI


def test_geocode_caches(http_mock):
    route = http_mock.get(url__regex=r".*geocoding-api.*").respond(json=GEOCODE_UDAIPUR)
    a = geocode("Udaipur")
    b = geocode("udaipur ")
    assert a["lat"] == 24.58 and a == b
    assert route.call_count == 1


def test_geocode_unknown_place_raises_tool_error(http_mock):
    http_mock.get(url__regex=r".*geocoding-api.*").respond(json={})
    with pytest.raises(ToolError):
        geocode("Xyzzyville")


def test_weather_forecast_window(http_mock):
    http_mock.get(url__regex=r".*geocoding-api.*").respond(json=GEOCODE_UDAIPUR)
    forecast = http_mock.get(url__regex=r".*api\.open-meteo\.com/v1/forecast.*").respond(json=FORECAST)
    start = date.today() + timedelta(days=3)
    out = get_weather("Udaipur", start.isoformat(), (start + timedelta(days=2)).isoformat())
    assert out["source"] == "forecast" and len(out["days"]) == 3
    assert forecast.call_count == 1
    get_weather("Udaipur", start.isoformat(), (start + timedelta(days=2)).isoformat())
    assert forecast.call_count == 1  # cached


def test_weather_far_future_returns_unavailable_without_calling_api(http_mock):
    http_mock.get(url__regex=r".*geocoding-api.*").respond(json=GEOCODE_UDAIPUR)
    forecast = http_mock.get(url__regex=r".*forecast.*").respond(json=FORECAST)
    start = date.today() + timedelta(days=40)
    out = get_weather("Udaipur", start.isoformat(), (start + timedelta(days=1)).isoformat())
    assert out["source"] == "unavailable" and forecast.call_count == 0


def test_weather_bad_dates():
    with pytest.raises(ToolError):
        get_weather("Udaipur", "25-10-2026", "2026-10-27")


def test_places_wikipedia_fallback_flags_source(http_mock):
    http_mock.get(url__regex=r".*geocoding-api.*").respond(json=GEOCODE_UDAIPUR)
    http_mock.get(url__regex=r".*wikipedia.*").respond(json=WIKI)
    out = find_places("Udaipur")
    assert out["source"] == "wikipedia" and out["results"][0]["name"] == "City Palace, Udaipur"
    assert "schools" in out["note"]


def test_places_google_when_key_set(http_mock, monkeypatch):
    from app import config

    monkeypatch.setattr(config.settings, "google_places_api_key", "test-key")
    http_mock.get(url__regex=r".*geocoding-api.*").respond(json=GEOCODE_UDAIPUR)
    http_mock.post(url__regex=r".*places\.googleapis\.com.*").respond(json={"places": [
        {"displayName": {"text": "City Palace"}, "formattedAddress": "Udaipur",
         "location": {"latitude": 24.57, "longitude": 73.68}, "rating": 4.6,
         "userRatingCount": 1200, "primaryType": "tourist_attraction"}]})
    out = find_places("Udaipur", query="museums")
    assert out["source"] == "google_places"
    assert out["results"][0] == {"name": "City Palace", "address": "Udaipur", "lat": 24.57,
                                 "lon": 73.68, "rating": 4.6, "reviews": 1200,
                                 "category": "tourist_attraction", "price_level": None}


def test_travel_matrix(http_mock):
    http_mock.get(url__regex=r".*/table/v1/driving/.*").respond(json={
        "code": "Ok", "durations": [[0, 600], [600, 0]], "distances": [[0, 4200], [4200, 0]]})
    out = travel_matrix([{"name": "A", "lat": 24.5, "lon": 73.6},
                         {"name": "B", "lat": 24.6, "lon": 73.7}])
    assert out["pairs"] == [{"from": "A", "to": "B", "minutes": 10, "km": 4.2}]
    with pytest.raises(ToolError):
        travel_matrix([{"name": "A", "lat": 1, "lon": 2}])


def test_currency(http_mock):
    http_mock.get(url__regex=r".*/USD$").respond(json={"rates": {"INR": 84.0}})
    out = convert_currency(10, "usd", "inr")
    assert out["converted"] == 840.0
    assert convert_currency(5, "INR", "INR")["rate"] == 1.0
    with pytest.raises(ToolError):
        convert_currency(1, "USD", "ZZZ")
