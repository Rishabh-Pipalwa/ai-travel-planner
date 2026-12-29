# Travel Planner web app

Mobile-first Next.js 16 frontend for the FastAPI backend in the parent folder.

## Run

```bash
npm install
copy .env.example .env.local      # Mac/Linux: cp
npm run dev                        # http://localhost:3000
```

The backend must be running on `BACKEND_URL` (default `http://localhost:8000`):

```bash
cd .. && .venv\Scripts\python -m uvicorn app.main:app --reload
```

## How it fits together

- The browser only ever calls same-origin `/api/backend/*`. The route handler at
  `src/app/api/backend/[...path]/route.ts` attaches auth and forwards to FastAPI, streaming
  Server-Sent Events through for live planning progress.
- Auth has two modes chosen by `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY`:
  - **dev** (unset): `/sign-in` stores an email in an httpOnly cookie and the proxy sends
    `X-User-Email`. Matches backend `AUTH_MODE=dev`.
  - **clerk** (set): Clerk handles sign-in; the proxy sends the session JWT as a Bearer
    token. Backend runs `AUTH_MODE=jwt` with Clerk's JWKS URL (see `.env.example`).
- `src/proxy.ts` (Next 16's middleware) redirects signed-out users to `/sign-in`.

## Pages

| Route | What it does |
|---|---|
| `/` | Trip list and free-plan usage banner |
| `/trips/new` | Trip form: destination, dates, budget, currency, interests, notes |
| `/trips/[id]` | Live progress while planning, the structured itinerary, chat refinement, Markdown download |
| `/sign-in` | Dev email form or Clerk `<SignIn />` |

Error states handled: 401 (signed out), 402 (free quota used), 409 (run already in
progress), 429 (rate limited), failed and timed-out runs, and `needs_info` when the planner
asks a question.

## Build

```bash
npm run build
npm start
```
