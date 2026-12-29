# Travel Planner AI: From Demo to Live Product

Date: 2026-10-19
Source: "Travel Planner AI Agent Complete Build Guide (Groq)" (single-file CLI demo)

## 1. What the demo is, and why it cannot go live as-is

The guide produces one Python file: an agent loop over three free tools (Open-Meteo weather, Wikipedia geosearch, write-a-Markdown-file), driven by Groq's free tier, used from a terminal by one person.

Blocking gaps for a live product:

| Area | Demo | Needed for production |
|---|---|---|
| Users | One terminal session, no identity | Accounts, sessions, multi-tenant data isolation |
| Storage | Markdown files on local disk | Database: users, trips, itinerary versions, chat history |
| Interface | `input()` loop | Web app (mobile-first), streaming responses |
| LLM | Groq free tier, hard daily caps | Paid tier with quota, fallback provider, cost tracking per request |
| Attractions | Wikipedia geosearch (returns schools, streets) | Real POI data with ratings, hours, categories |
| Weather | Open-Meteo free tier (non-commercial licence) | Open-Meteo commercial plan or equivalent paid API |
| Reliability | `MAX_STEPS`, retry on 400 | Timeouts, idempotent tool calls, background jobs, circuit breakers |
| Safety | None | Prompt-injection guard on tool output, input limits, abuse/rate limiting |
| Observability | `print()` | Structured logs, traces per agent run, token/cost metrics, alerts |
| Quality | Manual testing | Eval suite of fixed trip requests, regression gate on prompt changes |
| Legal | None | Terms of use, privacy policy, data-source licence compliance |

## 2. Product definition (recommended defaults)

- **Customer:** Indian domestic and short-haul travellers planning 1 to 7 day trips. India-first currency, dates, and cities.
- **Core promise:** describe the trip in one sentence, get a realistic day-by-day plan grounded in real weather and real places, refine it in chat, share or export it.
- **Not in v1:** booking flights/hotels, payments to vendors, group collaboration. These come after retention is proven.
- **Monetization (v1):** free tier (2 plans/month) plus a paid tier. Billing wiring can be deferred past launch, but usage metering cannot.

## 3. Target architecture

```
Browser (Next.js, mobile-first)
   |  HTTPS, SSE streaming
API (FastAPI, Python 3.12)
   |-- Auth (email magic link + Google OAuth, via Clerk or Auth.js-compatible JWT)
   |-- Trip service: create trip, run agent, revise, export
   |-- Agent runtime: provider-agnostic LLM client, tool registry, run tracer
   |-- Tools: weather, places, geocode, distance, currency, save_itinerary (DB, not disk)
   |-- Job queue (worker process, Redis-backed) for agent runs > a few seconds
Postgres (users, trips, itinerary_versions, messages, agent_runs, usage)
Redis (queue, rate limits, tool-result cache)
```

Hosting for launch: one Docker Compose stack on a single VPS (Hetzner/DigitalOcean) or Railway/Fly. Managed Postgres from day one. No Kubernetes until traffic justifies it.

### LLM layer
- Primary: Groq paid tier, `llama-3.3-70b-versatile` or newer tool-calling model, pinned by config.
- Fallback: a second OpenAI-compatible provider, switched automatically on 429/5xx. Same code path, different base URL.
- Every call records tokens, latency, cost, and model into `agent_runs`.
- Structured output for the itinerary (JSON schema), rendered to Markdown/HTML by us. The model never writes files.

### Tool layer
- **Geocode:** Open-Meteo geocoding is fine; cache results indefinitely.
- **Weather:** Open-Meteo commercial API key. Cache per (lat, lon, date) for 3 hours.
- **Places:** Google Places API (New) or Foursquare Places. Returns category, rating, opening hours, coordinates. Wikipedia stays only as an enrichment source for descriptions.
- **Distance:** OSRM (self-hosted or public demo for dev) or Google Distance Matrix, so each day's route is physically sensible.
- **Currency:** a free-tier FX API, cached daily.
- All tool outputs are wrapped as untrusted data in the prompt, truncated to a size cap, and stripped of instruction-like content.

### Data model (core tables)
- `users` (id, email, plan, created_at)
- `trips` (id, user_id, destination, start_date, end_date, budget, currency, interests, status)
- `itinerary_versions` (id, trip_id, version, content_json, created_by_run_id)
- `messages` (id, trip_id, role, content, created_at)
- `agent_runs` (id, trip_id, model, tokens_in, tokens_out, cost, steps, status, error, trace_json)
- `usage_counters` (user_id, period, plans_created)

### Reliability and safety
- Agent runs execute in a worker with a hard wall-clock timeout (90 s) and step cap; the API streams progress events to the client.
- Tool calls are idempotent and cached; a retry never double-writes.
- Per-user and per-IP rate limits; request size limits; profanity/abuse not needed for v1 but input length is.
- Secrets in environment/secret manager, never in the image.

### Observability
- JSON logs with request id and run id.
- OpenTelemetry traces: one span per LLM call and per tool call.
- Dashboards: p95 plan latency, run failure rate, cost per plan, daily active users.
- Alerts on failure rate > 5% and provider error spikes.

### Quality gate
- `evals/` with 25 fixed requests (clear, vague, misspelled city, far-future dates, follow-up edits, budget conflicts).
- Each eval asserts behaviour: asked for missing info, called weather before planning, stayed within budget, no invented weather numbers, valid JSON schema.
- CI runs evals on every prompt or model change; a drop blocks merge.

## 4. Delivery phases

**Phase 0 (decisions, 1 day):** confirm customer, provider budget, hosting account, domain, data-source plans (Places, Open-Meteo commercial).

**Phase 1 (core backend, ~1 week):** repo scaffold, Docker Compose, Postgres migrations, provider-agnostic agent runtime, tools with caching, structured itinerary schema, API endpoints, worker, eval suite v1. Deliverable: curl can create a trip and get a plan.

**Phase 2 (web app + auth, ~1 week):** Next.js app, sign-in, trip creation form, streaming plan view, chat refinement, export to PDF/share link, usage limits.

**Phase 3 (hardening, ~1 week):** load test, rate limits, tracing and dashboards, error states in UI, backups, privacy policy and terms, security review.

**Phase 4 (launch):** staging to production promotion, monitoring on-call, soft launch to a small cohort, feedback loop into evals.

## 4a. Finding from the first live eval run (2026-10-19)

- `llama-3.3-70b-versatile` is retired on Groq. The default is now `openai/gpt-oss-120b`.
- Groq's free tier caps every model at 8,000 tokens per minute. One plan needs 4 to 6 model
  calls of 2,000 to 5,000 tokens each, so a single plan takes about 3 minutes of waiting on
  the free tier and two concurrent users would starve each other. The product cannot launch
  on the free tier; the Groq Developer (paid) tier or a second provider as fallback is a
  Phase 0 requirement, not an optimisation.
- The agent code is otherwise correct against the live API: the vague-request and off-topic
  cases pass, and the itinerary schema is accepted after inlining JSON references.

## 4b. Switch to Gemini (2026-10-19, later the same day)

- Primary provider is now Gemini (`gemini-3.8-flash`) through its OpenAI-compatible endpoint;
  Groq stays configured as the automatic fallback. No code redesign was needed beyond two
  compatibility fixes: keeping the `title` property in the tool schema, and echoing Gemini's
  `thought_signature` back on replayed tool calls.
- Verified live: a full 2-day Jaipur plan completed in 4 steps (weather, places, routing,
  submit) at about $0.013 of tokens, within budget, using a real forecast.
- Gemini's free tier allows 20 requests per day per model. One plan uses 4 to 6 requests, so
  the free tier covers 3 to 5 plans a day. The full 12-case eval suite needs roughly 50
  requests and therefore a paid Gemini project (pay-as-you-go in Google AI Studio). Same
  conclusion as with Groq: paid LLM access is a Phase 0 requirement.

## 4c. Phase 2 delivered (2026-10-19)

- `web/`: Next.js 16 app (App Router, TypeScript, Tailwind). Same-origin proxy route attaches
  auth and streams SSE; dev email-cookie sign-in now, Clerk sign-in when keys are set, with
  the backend's JWT/JWKS settings documented in `web/.env.example`.
- Verified in the browser end to end against Gemini: sign-in, trip form, live progress steps,
  rendered itinerary with map links, follow-up chat producing version 2, Markdown download.
- Backend change found by the UI: run traces are now persisted while the agent runs, so
  progress streams instead of appearing only at the end.
- Compose now includes the `web` service. Docker itself is still not installed on this
  machine, so the Compose stack is unverified.

## 4d. Phase 3 delivered (2026-10-19)

What was built:

- **Tracing and metrics** (`app/telemetry.py`): one span per agent run (`agent.run`), per model
  call (`llm.complete`), per provider attempt inside it (`llm.request`, shows fallbacks) and per
  data-tool call (`tool.<name>`), plus counters/histograms for calls, tokens, latency and run
  outcomes. Exported over OTLP/HTTP when `OTEL_EXPORTER_OTLP_ENDPOINT` is set; a no-op otherwise.
- **Load test** (`loadtest/`): `stub_llm.py` is a dependency-free OpenAI-compatible server that
  answers every completion with a canned `submit_itinerary` call; `locustfile.py` creates a trip,
  polls to completion and downloads the Markdown. Results and the exact commands are in
  `loadtest/README.md`.
- **Backups** (`scripts/backup_db.sh`, `scripts/restore_db.sh`): `pg_dump` custom-format dumps to
  `backups/travel-<UTC stamp>.dump` with pruning, restore with `--clean`; both work through
  `docker compose exec db` or a direct `DATABASE_URL`. Documented as a manual step at the top of
  `docker-compose.yml`.
- **Security pass**: security-headers middleware (nosniff, Referrer-Policy, X-Frame-Options,
  Permissions-Policy, `Cache-Control: no-store` on `/v1/*`, HSTS only in prod); CORS now reads
  `ALLOWED_ORIGINS` (default `http://localhost:3000`, no credentials, explicit methods/headers)
  and prod boot refuses wildcard or non-https origins; tests in `tests/test_security.py` cover
  the headers, the CORS allow-list, a real RS256 JWT with and without the `email` claim, a
  tampered signature, and `AUTH_MODE=dev` being refused when `APP_ENV=prod` (both the settings
  check and the app lifespan).
- **CI** (`.github/workflows/ci.yml`): ruff + pytest on Python 3.12, `npm ci && npm run build`
  in `web/`, on pushes to `main` and all pull requests. Live evals stay manual.
- **Legal pages**: `/privacy` and `/terms` placeholders (bracketed items to fill, flagged as
  not yet reviewed by counsel), linked from a new site footer and reachable while signed out.

Verified locally:

- 47 pytest tests pass (32 existing + 15 new), ruff is clean, `npm run build` passes with the
  two new routes prerendered.
- Load test: 20 concurrent users for 60 s against the stub, 3,933 requests, 0 failures.
  p95 of `POST /v1/trips` 350 ms; p95 end-to-end plan 810 ms; 13 plans/s on SQLite with inline
  runs. The model, not the API, will set production latency (20 to 90 s per real plan).
- Tracing: an in-memory exporter in `tests/test_telemetry.py` asserts the LLM and tool spans and
  their attributes; the no-exporter path is asserted to be a no-op.
- One pre-existing API test (`test_needs_info_when_model_asks`) flaked once in four runs while
  the laptop was also running the web build; it polls a background thread on SQLite with a 10 s
  budget. Worth watching in CI.

Still needs Docker or a real environment:

- `backup_db.sh` / `restore_db.sh`: `pg_dump` is not installed here and Docker is absent, so the
  scripts are reviewed but have not been executed against Postgres. Run one backup and one
  restore on the Compose stack before relying on them.
- The OTLP exporter has not been pointed at a live collector; only the SDK wiring and the spans
  are tested. Start an otel-collector or Grafana Alloy, set the endpoint, and confirm spans and
  the `llm.*` metrics arrive.
- The load test should be rerun against Postgres + Redis + `RUN_MODE=worker` to replace the
  SQLite numbers; set `STUB_LATENCY_MS` to a realistic model latency to size the worker count.
- The CI workflow has not run yet (this folder is not a git repository). Expect the `web` job
  to need `web/package-lock.json` committed for `npm ci`.
- HSTS assumes TLS termination in front of the API; confirm the proxy forwards `https` before
  enabling `APP_ENV=prod`.
- Privacy policy and terms need the bracketed facts and a legal review.

## 5. Decisions needed from you

1. Customer and market (India-first B2C is the assumed default).
2. Monthly budget ceiling for LLM and Places APIs.
3. Hosting preference (single VPS vs Railway/Fly vs existing cloud account).
4. Auth preference (hosted provider like Clerk vs self-managed).
5. Whether billing must ship in v1 or can follow launch.

If these defaults are acceptable, Phase 1 can start immediately in this folder.
