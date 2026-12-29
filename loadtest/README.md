# Load test

Drives `POST /v1/trips` end to end with a **stub LLM**, so the test measures the API, the agent
loop, the database and the run dispatcher, not Gemini and not the data tools. The stub answers
every chat completion with a canned `submit_itinerary` tool call, so each run finishes in one
agent step and never calls a weather/places/routing service.

## Run it

Three terminals from the repo root (Windows paths shown; use `.venv/bin/python` elsewhere).

```bash
.venv\Scripts\python -I loadtest\stub_llm.py
```

```bash
set APP_ENV=dev&& set RUN_MODE=inline&& set DATABASE_URL=sqlite:///./loadtest.db&& set LLM_PRIMARY_BASE_URL=http://127.0.0.1:8089/v1&& set LLM_PRIMARY_API_KEY=stub&& set LLM_FALLBACK_API_KEY=&& set FREE_PLANS_PER_MONTH=1000&& set RATE_LIMIT_PER_MINUTE=100000&& .venv\Scripts\python -m uvicorn app.main:app --port 8010 --log-level warning
```

```bash
.venv\Scripts\python -m locust -f loadtest/locustfile.py --headless -u 20 -r 5 -t 60s --host http://127.0.0.1:8010 --csv loadtest/results/run
```

`pip install -e ".[loadtest]"` installs locust. `STUB_LATENCY_MS=1500` on the stub imitates a
real model's response time if you want to size worker counts rather than raw API throughput.
Each virtual user creates a fresh dev email per trip, so the free-plan quota and the per-user
rate limit do not throttle the run.

Against the Compose stack, point `--host` at `http://localhost:8000`, set the same
`LLM_PRIMARY_*` overrides in `.env`, and start the stub on a host port the `api` and `worker`
containers can reach (`http://host.docker.internal:8089/v1`).

## Results: local run, 2026-10-19

Machine: Windows 11 laptop, Python 3.12, SQLite file DB, `RUN_MODE=inline` (the API process
runs each agent on a thread), one uvicorn worker, stub latency 0 ms. 20 concurrent users ramped
at 5/s for 60 s. 3,933 requests, **0 failures**.

| Entry | Count | Median | p95 | p99 | Max |
|---|---|---|---|---|---|
| `POST /v1/trips` (202 accepted) | 782 | 81 ms | **350 ms** | 870 ms | 1,490 ms |
| `GET /v1/trips/{id}` (poll) | 1,599 | 29 ms | **72 ms** | 120 ms | 282 ms |
| `GET .../itinerary.md` | 776 | 23 ms | **64 ms** | 95 ms | 310 ms |
| plan end to end (create to run finished) | 776 | 400 ms | **810 ms** | 1,300 ms | 1,802 ms |

Throughput: 13 plans/s sustained (66 req/s total including polling).

What this says and does not say:

- The API layer and the agent loop add well under a second at 20 concurrent planners even on
  SQLite with inline runs. In production the model dominates: one real plan is 4 to 6 Gemini
  calls of 3 to 20 s each, so end-to-end latency will be 20 to 90 s regardless of this number.
- The tail on `POST /v1/trips` (p99 870 ms) is SQLite's single-writer lock under concurrent
  inserts plus the inline thread spawn. Postgres and `RUN_MODE=worker` remove both; rerun this
  against the Compose stack before launch and record the numbers here.
- Polling at 250 ms per user is the client pattern the web app avoids (it uses SSE); the poll
  numbers are still useful as the cost of a `GET` with three eager-loaded relations.
- CSV output lands in `loadtest/results/` (git-ignored).
