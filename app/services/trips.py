"""Trip lifecycle: create, converse, run the agent, persist versions. Runs are idempotent."""
from __future__ import annotations

import json
import threading
import time
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from app.agent.llm import ChatClient, LLMUnavailable, OpenAICompatClient
from app.agent.prompts import build_system_prompt
from app.agent.runtime import AgentResult, AgentTimeout, run_agent
from app.config import settings
from app.db import IS_SQLITE, SessionLocal
from app.logging import get_logger
from app.models import AgentRun, ItineraryVersion, Message, Trip, User
from app.schemas import TripCreate
from app.services.usage import consume_plan
from app.telemetry import agent_runs, tracer

log = get_logger(__name__)

_llm_factory = OpenAICompatClient  # tests swap this for a fake


def set_llm_factory(factory) -> None:
    global _llm_factory
    _llm_factory = factory


def _now() -> datetime:
    return datetime.now(UTC)


# ---------------------------------------------------------------- commands


def create_trip(db: Session, user: User, data: TripCreate) -> Trip:
    consume_plan(db, user)
    trip = Trip(user_id=user.id, destination=data.destination, start_date=data.start_date,
                end_date=data.end_date, budget=data.budget, currency=data.currency,
                interests=data.interests, status="planning")
    db.add(trip)
    db.flush()
    first = data.notes.strip() or (
        f"Plan a trip to {data.destination}"
        + (f". Interests: {', '.join(data.interests)}." if data.interests else ""))
    db.add(Message(trip_id=trip.id, role="user", content=first))
    run = AgentRun(trip_id=trip.id, user_id=user.id, status="queued")
    db.add(run)
    db.commit()
    _dispatch(run.id)
    return trip


def add_message(db: Session, trip: Trip, content: str) -> AgentRun:
    active = db.scalar(select(AgentRun).where(AgentRun.trip_id == trip.id,
                                              AgentRun.status.in_(("queued", "running"))))
    if active:
        raise RunInProgress(active.id)
    db.add(Message(trip_id=trip.id, role="user", content=content))
    trip.status = "planning"
    run = AgentRun(trip_id=trip.id, user_id=trip.user_id, status="queued")
    db.add(run)
    db.commit()
    _dispatch(run.id)
    return run


class RunInProgress(Exception):
    def __init__(self, run_id: str) -> None:
        super().__init__("a run is already in progress for this trip")
        self.run_id = run_id


def _dispatch(run_id: str) -> None:
    """In inline mode the API process executes the run on a background thread.
    In worker mode the row stays queued until a worker claims it."""
    if settings.run_mode == "inline":
        threading.Thread(target=execute_run, args=(run_id,), daemon=True,
                         name=f"run-{run_id[:8]}").start()


# ---------------------------------------------------------------- queries


def get_trip(db: Session, user: User, trip_id: str) -> Trip | None:
    return db.scalar(select(Trip).where(Trip.id == trip_id, Trip.user_id == user.id)
                     .options(selectinload(Trip.versions), selectinload(Trip.messages),
                              selectinload(Trip.runs)))


def list_trips(db: Session, user: User) -> list[Trip]:
    return list(db.scalars(select(Trip).where(Trip.user_id == user.id)
                           .order_by(Trip.created_at.desc()).limit(100)))


def latest_version(trip: Trip) -> ItineraryVersion | None:
    return trip.versions[-1] if trip.versions else None


def latest_run(trip: Trip) -> AgentRun | None:
    return trip.runs[-1] if trip.runs else None


# ---------------------------------------------------------------- execution


def claim_next_run(db: Session) -> str | None:
    """Atomically claim one queued run (worker mode). Uses SKIP LOCKED on Postgres."""
    stmt = select(AgentRun.id).where(AgentRun.status == "queued").order_by(AgentRun.created_at)
    if not IS_SQLITE:
        stmt = stmt.with_for_update(skip_locked=True)
    run_id = db.scalar(stmt.limit(1))
    if run_id is None:
        return None
    updated = db.execute(update(AgentRun).where(AgentRun.id == run_id, AgentRun.status == "queued")
                         .values(status="running", claimed_at=_now())).rowcount
    db.commit()
    return run_id if updated else None


def requeue_stuck_runs(db: Session) -> int:
    """Runs whose worker died: back to queued once, then failed."""
    cutoff = _now() - timedelta(seconds=settings.agent_timeout_seconds * 2)
    stuck = list(db.scalars(select(AgentRun).where(AgentRun.status == "running",
                                                   AgentRun.claimed_at < cutoff)))
    for run in stuck:
        run.status, run.error, run.finished_at = "failed", "worker lost", _now()
        trip = db.get(Trip, run.trip_id)
        if trip:
            trip.status = "failed"
    db.commit()
    return len(stuck)


def execute_run(run_id: str, llm: ChatClient | None = None) -> None:
    """Run the agent for one queued/claimed run and persist everything. Safe to call once."""
    db = SessionLocal()
    t0 = time.perf_counter()
    try:
        with tracer.start_as_current_span("agent.run", attributes={"run.id": run_id}) as span:
            _execute_run(db, run_id, llm, t0, span)
    finally:
        db.close()


def _execute_run(db: Session, run_id: str, llm: ChatClient | None, t0: float, span) -> None:
    run = db.get(AgentRun, run_id)
    if run is None or run.status not in ("queued", "running"):
        return
    run.status, run.claimed_at = "running", _now()
    db.commit()
    trip = get_trip_any(db, run.trip_id)
    span.set_attribute("trip.id", trip.id)
    messages = _build_messages(trip)
    def progress(partial: AgentResult) -> None:
        # Persist steps/trace as they happen so the SSE endpoint can stream progress.
        run.steps = partial.steps
        run.trace = list(partial.trace[-200:])
        db.commit()

    try:
        client = llm or _llm_factory()
        result = run_agent(messages, client, on_event=progress)
    except AgentTimeout as e:
        _finish(db, run, trip, None, "timed_out", str(e), t0)
        return
    except LLMUnavailable as e:
        _finish(db, run, trip, None, "failed", str(e), t0)
        return
    except Exception as e:
        log.exception("run.crashed", run_id=run_id)
        _finish(db, run, trip, None, "failed", f"{type(e).__name__}: {e}", t0)
        return
    _finish(db, run, trip, result, "succeeded" if result.kind != "error" else "failed",
            result.error, t0)


def get_trip_any(db: Session, trip_id: str) -> Trip:
    trip = db.scalar(select(Trip).where(Trip.id == trip_id)
                     .options(selectinload(Trip.versions), selectinload(Trip.messages)))
    if trip is None:
        raise LookupError(trip_id)
    return trip


def _build_messages(trip: Trip) -> list[dict[str, Any]]:
    msgs: list[dict[str, Any]] = [{"role": "system", "content": build_system_prompt(trip)}]
    current = latest_version(trip)
    history = trip.messages[-12:]  # bounded context window
    for m in history:
        msgs.append({"role": m.role, "content": m.content})
    if current is not None:
        # Inject the current plan right before the latest user message so edits are grounded.
        plan_json = json.dumps(current.content, ensure_ascii=False)
        msgs.insert(len(msgs) - 1, {"role": "assistant", "content":
                    f"Current saved itinerary (version {current.version}), as JSON:\n{plan_json}"})
    return msgs


def _finish(db: Session, run: AgentRun, trip: Trip, result: AgentResult | None, status: str,
            error: str | None, t0: float) -> None:
    run.status = status
    run.error = error
    run.finished_at = _now()
    run.latency_ms = round((time.perf_counter() - t0) * 1000)
    if result is not None:
        run.steps = result.steps
        run.tokens_in, run.tokens_out = result.usage.tokens_in, result.usage.tokens_out
        run.cost_usd = round(result.usage.cost_usd, 6)
        run.provider, run.model = result.provider, result.model
        run.trace = result.trace[-200:]
        if result.kind == "itinerary" and result.itinerary is not None:
            version = (latest_version(trip).version + 1) if trip.versions else 1
            db.add(ItineraryVersion(trip_id=trip.id, version=version,
                                    content=result.itinerary.model_dump(mode="json"),
                                    created_by_run_id=run.id))
            trip.status = "planned"
        elif result.kind == "needs_info":
            trip.status = "needs_info"
        elif result.kind == "reply":
            trip.status = "planned" if trip.versions else "needs_info"
        else:
            trip.status = "failed"
        db.add(Message(trip_id=trip.id, role="assistant", content=result.reply))
    else:
        trip.status = "failed"
        db.add(Message(trip_id=trip.id, role="assistant",
                       content="Sorry, planning failed. Please try again in a moment."))
    db.commit()
    agent_runs.add(1, {"status": status, "provider": run.provider or "none"})
    log.info("run.finished", run_id=run.id, status=status, steps=run.steps,
             tokens_in=run.tokens_in, tokens_out=run.tokens_out, cost_usd=run.cost_usd,
             latency_ms=run.latency_ms)
