"""Locust scenario: create a trip, wait for the plan, read it back.

Requires the API running against loadtest/stub_llm.py (see loadtest/README.md). Each virtual
user signs in as a fresh dev email per trip so the free-plan quota and per-user rate limit do
not interfere with throughput; the test measures the API, the agent loop and the database.

    locust -f loadtest/locustfile.py --headless -u 20 -r 5 -t 60s \
        --host http://127.0.0.1:8000 --csv loadtest/results/run

Reported entries:
  POST /v1/trips              request latency of trip creation (202)
  GET  /v1/trips/[id]         each poll
  plan:end_to_end             create -> run finished (custom timer, failures = run not succeeded)
"""
from __future__ import annotations

import time
import uuid

from locust import HttpUser, between, events, task

TRIP = {"destination": "Udaipur", "start_date": "2026-10-25", "end_date": "2026-10-27",
        "budget": 15000, "currency": "INR", "interests": ["history", "street food"],
        "notes": "Plan 3 days, I like history and food"}

POLL_INTERVAL_S = 0.25
PLAN_TIMEOUT_S = 60


class Planner(HttpUser):
    wait_time = between(0.5, 1.5)

    @task
    def plan_a_trip(self) -> None:
        headers = {"X-User-Email": f"load-{uuid.uuid4().hex[:10]}@example.com"}
        t0 = time.perf_counter()
        r = self.client.post("/v1/trips", json=TRIP, headers=headers, name="POST /v1/trips")
        if r.status_code != 202:
            self._fire("plan:end_to_end", t0, Exception(f"create failed: {r.status_code}"))
            return
        trip_id = r.json()["id"]

        deadline = time.time() + PLAN_TIMEOUT_S
        status = None
        while time.time() < deadline:
            g = self.client.get(f"/v1/trips/{trip_id}", headers=headers,
                                name="GET /v1/trips/[id]")
            run = g.json().get("latest_run") if g.status_code == 200 else None
            status = run["status"] if run else None
            if status in ("succeeded", "failed", "timed_out"):
                break
            time.sleep(POLL_INTERVAL_S)
        err = None if status == "succeeded" else Exception(f"run ended as {status}")
        self._fire("plan:end_to_end", t0, err)

        if err is None:
            self.client.get(f"/v1/trips/{trip_id}/itinerary.md", headers=headers,
                            name="GET /v1/trips/[id]/itinerary.md")

    @staticmethod
    def _fire(name: str, t0: float, exc: Exception | None) -> None:
        events.request.fire(request_type="PLAN", name=name,
                            response_time=(time.perf_counter() - t0) * 1000,
                            response_length=0, exception=exc, context={})
