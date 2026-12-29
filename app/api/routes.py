from __future__ import annotations

import asyncio
import json

from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import PlainTextResponse
from sqlalchemy import select, text
from sqlalchemy.orm import Session
from sse_starlette.sse import EventSourceResponse

from app.auth import current_user
from app.config import settings
from app.db import SessionLocal, get_db
from app.models import AgentRun, User
from app.schemas import (
    Itinerary,
    ItineraryVersionOut,
    MessageIn,
    RunOut,
    TripCreate,
    TripDetailOut,
    TripOut,
    UsageOut,
)
from app.services import trips as svc
from app.services.usage import (
    PLAN_LIMITS,
    QuotaExceeded,
    RateLimited,
    check_rate_limit,
    current_period,
    get_counter,
)

router = APIRouter()
v1 = APIRouter(prefix="/v1")


# ---------------------------------------------------------------- health


@router.get("/health", include_in_schema=False)
def health() -> dict:
    return {"status": "ok", "env": settings.app_env}


@router.get("/ready", include_in_schema=False)
def ready(db: Session = Depends(get_db)) -> dict:
    db.execute(text("SELECT 1"))
    return {"status": "ready"}


# ---------------------------------------------------------------- helpers


def _rate_limited_user(user: User = Depends(current_user)) -> User:
    try:
        check_rate_limit(user.id)
    except RateLimited as e:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, str(e)) from e
    return user


def _detail(trip) -> TripDetailOut:
    out = TripDetailOut.model_validate(trip)
    v, r = svc.latest_version(trip), svc.latest_run(trip)
    out.latest_itinerary = ItineraryVersionOut.model_validate(v) if v else None
    out.latest_run = RunOut.model_validate(r) if r else None
    return out


def _load(db: Session, user: User, trip_id: str):
    trip = svc.get_trip(db, user, trip_id)
    if trip is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "trip not found")
    return trip


# ---------------------------------------------------------------- trips


@v1.post("/trips", response_model=TripDetailOut, status_code=status.HTTP_202_ACCEPTED)
def create_trip(data: TripCreate, db: Session = Depends(get_db),
                user: User = Depends(_rate_limited_user)):
    try:
        trip = svc.create_trip(db, user, data)
    except QuotaExceeded as e:
        raise HTTPException(status.HTTP_402_PAYMENT_REQUIRED, str(e)) from e
    return _detail(_load(db, user, trip.id))


@v1.get("/trips", response_model=list[TripOut])
def list_trips(db: Session = Depends(get_db), user: User = Depends(current_user)):
    return svc.list_trips(db, user)


@v1.get("/trips/{trip_id}", response_model=TripDetailOut)
def get_trip(trip_id: str, db: Session = Depends(get_db), user: User = Depends(current_user)):
    return _detail(_load(db, user, trip_id))


@v1.post("/trips/{trip_id}/messages", response_model=RunOut,
         status_code=status.HTTP_202_ACCEPTED)
def post_message(trip_id: str, data: MessageIn, db: Session = Depends(get_db),
                 user: User = Depends(_rate_limited_user)):
    trip = _load(db, user, trip_id)
    try:
        return svc.add_message(db, trip, data.content)
    except svc.RunInProgress as e:
        raise HTTPException(status.HTTP_409_CONFLICT,
                            {"message": str(e), "run_id": e.run_id}) from e


@v1.get("/trips/{trip_id}/runs/{run_id}", response_model=RunOut)
def get_run(trip_id: str, run_id: str, db: Session = Depends(get_db),
            user: User = Depends(current_user)):
    run = db.scalar(select(AgentRun).where(AgentRun.id == run_id, AgentRun.trip_id == trip_id,
                                           AgentRun.user_id == user.id))
    if run is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "run not found")
    return run


@v1.get("/trips/{trip_id}/itinerary.md", response_class=PlainTextResponse)
def itinerary_markdown(trip_id: str, db: Session = Depends(get_db),
                       user: User = Depends(current_user)):
    trip = _load(db, user, trip_id)
    v = svc.latest_version(trip)
    if v is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no itinerary yet")
    return Itinerary.model_validate(v.content).to_markdown()


@v1.get("/trips/{trip_id}/events")
async def trip_events(trip_id: str, request: Request, user: User = Depends(current_user)):
    """Server-sent events: run progress until the latest run reaches a terminal state."""
    with SessionLocal() as db:
        if svc.get_trip(db, user, trip_id) is None:
            raise HTTPException(status.HTTP_404_NOT_FOUND, "trip not found")

    def snapshot() -> tuple[dict, bool]:
        with SessionLocal() as db:
            trip = svc.get_trip(db, user, trip_id)
            run = svc.latest_run(trip)
            if run is None:
                return {"status": trip.status, "events": []}, True
            terminal = run.status in ("succeeded", "failed", "timed_out")
            return {"run_id": run.id, "status": run.status, "trip_status": trip.status,
                    "steps": run.steps,
                    "events": [e["event"] + (f":{e['tool']}" if e.get("tool") else "")
                               for e in (run.trace or [])],
                    "error": run.error}, terminal

    async def gen():
        sent = 0
        for _ in range(settings.agent_timeout_seconds * 4):
            if await request.is_disconnected():
                return
            data, terminal = await asyncio.to_thread(snapshot)
            new = data.get("events", [])[sent:]
            for ev in new:
                yield {"event": "step", "data": ev}
            sent += len(new)
            if terminal:
                yield {"event": "done", "data": json.dumps({k: v for k, v in data.items()
                                                            if k != "events"})}
                return
            await asyncio.sleep(0.5)
        yield {"event": "done", "data": json.dumps({"status": "timeout"})}

    return EventSourceResponse(gen())


# ---------------------------------------------------------------- account


@v1.get("/me/usage", response_model=UsageOut)
def usage(db: Session = Depends(get_db), user: User = Depends(current_user)):
    counter = get_counter(db, user)
    db.commit()
    return UsageOut(plan=user.plan, period=current_period(), plans_created=counter.plans_created,
                    plans_limit=PLAN_LIMITS.get(user.plan))


router.include_router(v1)
