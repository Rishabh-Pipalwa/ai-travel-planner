# AI Travel Planner

[![CI](https://github.com/Rishabh-Pipalwa/ai-travel-planner/actions/workflows/ci.yml/badge.svg)](https://github.com/Rishabh-Pipalwa/ai-travel-planner/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/python-3.12-blue)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115+-009688)
![Next.js](https://img.shields.io/badge/Next.js-16-black)
![Tests](https://img.shields.io/badge/tests-47%20passing-brightgreen)

An LLM agent that plans trips from real data. A user describes a trip, the agent checks the
actual weather forecast, finds real places, measures travel times between them, and returns a
structured day-by-day itinerary within budget. The user then refines the plan in chat.

This is a full-stack, production-oriented build rather than a notebook demo: a FastAPI backend
with a hand-written agent runtime, a Next.js web app, Postgres migrations, a background worker,
auth, quotas, tracing, a load test and CI.

## Highlights

- **Agent runtime written from scratch** (no LangChain). A bounded think, act, observe loop with
  a step limit, a wall-clock timeout, malformed tool-call recovery and a full per-run trace.
  See [`app/agent/runtime.py`](app/agent/runtime.py).
- **Structured output the model cannot fake.** The run only finishes when the model calls
  `submit_itinerary` with JSON that validates against a Pydantic schema. Rejected plans are sent
  back to the model with the validation errors.
- **Provider-agnostic LLM layer with automatic fallback.** Any OpenAI-compatible endpoint works.
  Gemini is the primary and Groq the fallback on rate limits, timeouts and 5xx errors, with
  per-run token and cost accounting.
- **Grounded in real data.** Tools for weather (Open-Meteo), places (Google Places, with a
  Wikipedia fallback), travel-time matrices (OSRM) and currency conversion, all cached.
- **Prompt-injection defence.** Tool output is treated as untrusted data: it is size-capped and
  scrubbed before it reaches the model. See [`app/agent/sanitize.py`](app/agent/sanitize.py).
- **Live progress in the UI.** Runs execute in a background worker and stream each step to the
  browser over Server-Sent Events.
- **Hardened.** JWT/JWKS auth, per-user quotas and rate limits, security headers, a CORS
  allow-list, and boot checks that refuse to start a misconfigured production deployment.
- **Observable.** OpenTelemetry spans for every agent run, model call and tool call, plus
  metrics for tokens, latency and failures.
- **Tested.** 47 offline tests with a scripted fake LLM and mocked HTTP, a behavioural eval suite
  for the live model, a load test, and GitHub Actions CI.

## Architecture

```mermaid
flowchart LR
    U[Browser] --> W[Next.js 16 web app]
    W -->|same-origin proxy, attaches auth| A[FastAPI API]
    A -->|SSE progress| W
    A --> DB[(Postgres)]
    A --> R[(Redis: cache and rate limits)]
    A -->|queued run| K[Worker]
    K --> DB
    K --> RT[Agent runtime]
    RT -->|chat + tool calls| L[LLM: Gemini, Groq fallback]
    RT --> T1[Weather: Open-Meteo]
    RT --> T2[Places: Google / Wikipedia]
    RT --> T3[Routing: OSRM]
    RT --> T4[Currency]
    RT -.->|spans and metrics| O[OpenTelemetry collector]
```

How one plan is produced:

1. The web app posts the trip. The API checks auth, the rate limit and the monthly quota, stores
   the trip, and queues an agent run.
2. A worker claims the run and starts the agent loop with the trip facts in the system prompt.
3. The model calls data tools. Each result is sanitised, cached and appended to the conversation.
4. The model calls `submit_itinerary`. The JSON is validated; if it fails, the errors go back to
   the model for another attempt.
5. The itinerary is saved as a new version. Follow-up chat messages create further versions, so
   earlier plans are never lost.

## Tech stack

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, SQLAlchemy 2, Pydantic 2, Alembic |
| Agent | Custom runtime, OpenAI-compatible SDK, Gemini primary, Groq fallback |
| Frontend | Next.js 16 (App Router), React 19, TypeScript, Tailwind CSS 4 |
| Data | Postgres in production, SQLite in development, Redis for cache and rate limits |
| Auth | JWT verified against JWKS (Clerk, Auth0, Supabase, Cognito), dev header mode locally |
| Observability | OpenTelemetry traces and metrics over OTLP, structlog JSON logs with request ids |
| Quality | pytest, respx, ruff, locust, GitHub Actions |
| Deployment | Docker, Docker Compose (API, worker, web, Postgres, Redis, migrations) |

## Results

| Measure | Result |
|---|---|
| Offline test suite | 47 tests passing, ruff clean |
| Live plan against Gemini | 2-day plan in 4 agent steps, about $0.013 of tokens, within budget |
| Load test, 20 concurrent users, 60 s | 3,933 requests, 0 failures |
| p95 trip creation (`POST /v1/trips`) | 350 ms |
| p95 end-to-end plan with a stubbed model | 810 ms |
| Throughput | 13 plans per second on SQLite with inline runs |

The load test uses a stub LLM so it measures the API, the agent loop and the database rather
than the model provider. Method and caveats are in [`loadtest/README.md`](loadtest/README.md).

## Quick start

You need Python 3.12+, Node 20+ and a free [Gemini API key](https://aistudio.google.com/apikey).

**1. Backend**

```bash
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -e ".[dev]"
copy .env.example .env            # macOS/Linux: cp   then set LLM_PRIMARY_API_KEY
uvicorn app.main:app --reload
```

The API runs on http://localhost:8000 with interactive docs at `/docs`. Development defaults
need nothing else installed: SQLite, an in-memory cache, and the agent running inside the API
process.

**2. Web app**

```bash
cd web
npm install
copy .env.example .env.local      # macOS/Linux: cp
npm run dev
```

Open http://localhost:3000, sign in with any email, and create a trip.

**3. Or call the API directly**

```bash
curl -X POST localhost:8000/v1/trips -H "Content-Type: application/json" \
  -H "X-User-Email: you@example.com" \
  -d '{"destination":"Udaipur","start_date":"2026-10-25","end_date":"2026-10-27","budget":15000,"interests":["history","street food"]}'
```

Poll `GET /v1/trips/{id}` or stream `GET /v1/trips/{id}/events` until the run succeeds, then
fetch `GET /v1/trips/{id}/itinerary.md` for the rendered plan.

**Full stack with Docker**

```bash
cp .env.example .env
docker compose up --build
```

This starts Postgres, Redis, migrations, the API, one worker and the web app.

## Testing

```bash
pytest                                     # 47 offline tests, no API key needed
ruff check app tests evals loadtest        # lint
python -m evals.run_evals --min-pass 0.9   # behavioural evals against the live model
```

- **Unit and API tests** script the model's replies with a fake LLM and mock every outbound HTTP
  call, so they are fast and deterministic.
- **Security tests** sign real RS256 tokens against a local key to check that JWTs without an
  email claim or with a tampered signature are rejected, and that the app refuses to boot in
  production with development auth.
- **Evals** check behaviour rather than wording: did the agent ask for missing details, call the
  weather tool before planning, stay within budget, and return valid JSON.
- **Load test** instructions are in [`loadtest/README.md`](loadtest/README.md).

## Project structure

| Path | Purpose |
|---|---|
| [`app/agent/runtime.py`](app/agent/runtime.py) | The agent loop, terminal tools, tracing |
| [`app/agent/llm.py`](app/agent/llm.py) | Provider-agnostic chat client with fallback and cost accounting |
| [`app/agent/tools/`](app/agent/tools) | Weather, places, routing and currency tools |
| [`app/agent/sanitize.py`](app/agent/sanitize.py) | Untrusted tool output handling |
| [`app/schemas.py`](app/schemas.py) | The itinerary contract the model must satisfy |
| [`app/services/trips.py`](app/services/trips.py) | Trip lifecycle, run execution, itinerary versioning |
| [`app/services/usage.py`](app/services/usage.py) | Quotas and rate limits |
| [`app/auth.py`](app/auth.py) | JWT/JWKS and development auth |
| [`app/telemetry.py`](app/telemetry.py) | OpenTelemetry spans and metrics |
| [`app/worker.py`](app/worker.py) | Background worker that claims and executes runs |
| [`web/`](web) | Next.js app: sign-in, trip form, live progress, itinerary view, chat |
| [`tests/`](tests), [`evals/`](evals), [`loadtest/`](loadtest) | Test suite, live evals, load test |
| [`scripts/`](scripts) | Postgres backup and restore |
| [`alembic/`](alembic) | Database migrations |
| [`PRODUCTION_PLAN.md`](PRODUCTION_PLAN.md) | Roadmap and engineering log, including what is and is not verified |

## Configuration

All settings are environment variables, documented in [`.env.example`](.env.example). No
secrets are committed. When `APP_ENV=prod` the app refuses to start unless these hold:

- JWT auth is enabled, with a JWKS URL and issuer
- Postgres and Redis are configured, and runs go through the worker
- `ALLOWED_ORIGINS` lists explicit `https://` origins
- `SECRET_KEY` is random and at least 32 characters
- The LLM, weather and places API keys are set

## Status and roadmap

Phases 1 to 3 of [`PRODUCTION_PLAN.md`](PRODUCTION_PLAN.md) are complete: backend, web app and
hardening. The project has been run and verified locally end to end against Gemini. It has not
been deployed to a public environment yet.

Still to do:

- Run the Docker Compose stack, backups and OTLP export against real infrastructure
- Billing and paid plans
- PDF export and shareable links
- Legal review of the privacy policy and terms placeholders
- Staging to production promotion and a soft launch

## Author

Built by [Rishabh Pipalwa](https://github.com/Rishabh-Pipalwa).
