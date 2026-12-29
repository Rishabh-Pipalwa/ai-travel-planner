"""Per-user plan quotas and per-minute rate limits."""
from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.cache import cache
from app.config import settings
from app.models import UsageCounter, User

PLAN_LIMITS: dict[str, int | None] = {"free": settings.free_plans_per_month, "pro": None}


class QuotaExceeded(Exception):
    pass


class RateLimited(Exception):
    pass


def current_period() -> str:
    return datetime.now(UTC).strftime("%Y-%m")


def get_counter(db: Session, user: User) -> UsageCounter:
    period = current_period()
    counter = db.scalar(select(UsageCounter).where(UsageCounter.user_id == user.id,
                                                   UsageCounter.period == period))
    if counter is None:
        counter = UsageCounter(user_id=user.id, period=period, plans_created=0)
        db.add(counter)
        db.flush()
    return counter


def consume_plan(db: Session, user: User) -> UsageCounter:
    """Reserve one plan creation for this user or raise QuotaExceeded. Caller commits."""
    counter = get_counter(db, user)
    limit = PLAN_LIMITS.get(user.plan)
    if limit is not None and counter.plans_created >= limit:
        raise QuotaExceeded(f"{user.plan} plan allows {limit} new trips per month")
    counter.plans_created += 1
    return counter


def check_rate_limit(user_key: str) -> None:
    n = cache.incr(f"rl:{user_key}:{datetime.now(UTC).strftime('%Y%m%d%H%M')}", ttl=120)
    if n > settings.rate_limit_per_minute:
        raise RateLimited("too many requests, slow down")
