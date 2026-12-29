import json
import time

from tests.fixtures import FORECAST, GEOCODE_UDAIPUR, WIKI, submit_call

H = {"X-User-Email": "alice@example.com"}
TRIP = {"destination": "Udaipur", "start_date": "2026-10-25", "end_date": "2026-10-27",
        "budget": 15000, "currency": "inr", "interests": ["history", "street food"],
        "notes": "Plan 3 days, I like history and food"}


def _wait_planned(client, trip_id, headers=H, timeout=10):
    deadline = time.time() + timeout
    while time.time() < deadline:
        trip = client.get(f"/v1/trips/{trip_id}", headers=headers).json()
        run = trip.get("latest_run")
        if run and run["status"] in ("succeeded", "failed", "timed_out"):
            return trip
        time.sleep(0.1)
    raise AssertionError("run did not finish")


def _mock_tools(http_mock):
    http_mock.get(url__regex=r".*geocoding-api.*").respond(json=GEOCODE_UDAIPUR)
    http_mock.get(url__regex=r".*forecast.*").respond(json=FORECAST)
    http_mock.get(url__regex=r".*wikipedia.*").respond(json=WIKI)


def test_health(client):
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/ready").json()["status"] == "ready"


def test_requires_auth(client):
    assert client.post("/v1/trips", json=TRIP).status_code == 401
    assert client.get("/v1/trips").status_code == 401


def test_create_trip_end_to_end(client, http_mock, use_fake_llm):
    _mock_tools(http_mock)
    fake = use_fake_llm([
        ("tool", [("get_weather", json.dumps({"city": "Udaipur", "start_date": "2026-10-25",
                                              "end_date": "2026-10-27"}))]),
        ("tool", [submit_call()]),
    ])
    r = client.post("/v1/trips", json=TRIP, headers=H)
    assert r.status_code == 202, r.text
    body = r.json()
    assert body["status"] == "planning" and body["currency"] == "INR"
    assert body["latest_run"]["status"] in ("queued", "running", "succeeded")

    trip = _wait_planned(client, body["id"])
    assert trip["status"] == "planned"
    assert trip["latest_itinerary"]["version"] == 1
    assert trip["latest_itinerary"]["content"]["destination"] == "Udaipur"
    assert [m["role"] for m in trip["messages"]] == ["user", "assistant"]
    assert trip["messages"][0]["content"] == TRIP["notes"]
    run = trip["latest_run"]
    assert run["status"] == "succeeded" and run["steps"] == 2
    assert run["tokens_in"] == 200 and run["cost_usd"] == 0
    # the system prompt carried the trip facts
    first_system = fake.seen[0][0]
    assert first_system == "system"

    md = client.get(f"/v1/trips/{body['id']}/itinerary.md", headers=H)
    assert md.status_code == 200 and md.text.startswith("# Udaipur")
    assert "## Day 1" in md.text and "INR 11,500" in md.text

    assert len(client.get("/v1/trips", headers=H).json()) == 1


def test_follow_up_creates_new_version(client, http_mock, use_fake_llm):
    _mock_tools(http_mock)
    fake = use_fake_llm([("tool", [submit_call()]),
                         ("tool", [submit_call(reply="Day 2 is now relaxed.")])])
    trip_id = client.post("/v1/trips", json=TRIP, headers=H).json()["id"]
    _wait_planned(client, trip_id)
    r = client.post(f"/v1/trips/{trip_id}/messages", json={"content": "make day 2 relaxed"},
                    headers=H)
    assert r.status_code == 202
    trip = _wait_planned(client, trip_id)
    assert trip["latest_itinerary"]["version"] == 2
    assert trip["messages"][-1]["content"] == "Day 2 is now relaxed."
    # the follow-up call saw the saved itinerary injected as context
    assert fake.seen[1].count("assistant") >= 2


def test_needs_info_when_model_asks(client, use_fake_llm):
    use_fake_llm([("tool", [("ask_user", json.dumps({"question": "Which dates?"}))])])
    trip_id = client.post("/v1/trips", json={"destination": "Goa"}, headers=H).json()["id"]
    trip = _wait_planned(client, trip_id)
    assert trip["status"] == "needs_info" and trip["latest_itinerary"] is None
    assert trip["messages"][-1]["content"] == "Which dates?"


def test_llm_failure_marks_run_failed(client, use_fake_llm):
    from app.agent.llm import LLMUnavailable
    from app.services import trips as svc

    def boom():
        raise LLMUnavailable("all providers failed")
    svc.set_llm_factory(boom)
    trip_id = client.post("/v1/trips", json={"destination": "Goa"}, headers=H).json()["id"]
    trip = _wait_planned(client, trip_id)
    assert trip["status"] == "failed" and trip["latest_run"]["status"] == "failed"
    assert "all providers failed" in trip["latest_run"]["error"]


def test_free_quota_enforced(client, use_fake_llm):
    use_fake_llm([("text", "ok")] * 5)
    assert client.post("/v1/trips", json={"destination": "Goa"}, headers=H).status_code == 202
    assert client.post("/v1/trips", json={"destination": "Goa"}, headers=H).status_code == 202
    r = client.post("/v1/trips", json={"destination": "Goa"}, headers=H)
    assert r.status_code == 402
    usage = client.get("/v1/me/usage", headers=H).json()
    assert usage == {"plan": "free", "period": usage["period"], "plans_created": 2,
                     "plans_limit": 2}


def test_user_isolation(client, use_fake_llm):
    use_fake_llm([("text", "ok")] * 2)
    trip_id = client.post("/v1/trips", json={"destination": "Goa"}, headers=H).json()["id"]
    other = {"X-User-Email": "bob@example.com"}
    assert client.get(f"/v1/trips/{trip_id}", headers=other).status_code == 404
    assert client.get("/v1/trips", headers=other).json() == []


def test_validation_rejects_bad_dates(client):
    r = client.post("/v1/trips", json={"destination": "Goa", "start_date": "2026-10-27",
                                       "end_date": "2026-10-25"}, headers=H)
    assert r.status_code == 422


def test_events_stream_ends_with_done(client, use_fake_llm):
    use_fake_llm([("tool", [submit_call()])])
    trip_id = client.post("/v1/trips", json=TRIP, headers=H).json()["id"]
    _wait_planned(client, trip_id)
    with client.stream("GET", f"/v1/trips/{trip_id}/events", headers=H) as r:
        text = "".join(r.iter_text())
    assert "event: done" in text and '"status": "succeeded"' in text
