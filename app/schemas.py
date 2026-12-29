"""Pydantic schemas: the itinerary contract the model must satisfy, plus API I/O."""
from __future__ import annotations

import datetime as _dt
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

# ---------------------------------------------------------------- itinerary contract


class Stop(BaseModel):
    name: str = Field(max_length=200)
    slot: Literal["morning", "afternoon", "evening"]
    description: str = Field(max_length=600)
    category: str = Field(default="sight", max_length=50)
    lat: float | None = None
    lon: float | None = None
    estimated_cost: float = Field(default=0, ge=0)
    duration_minutes: int = Field(default=90, ge=15, le=720)


class DayPlan(BaseModel):
    day: int = Field(ge=1)
    date: _dt.date | None = None
    title: str = Field(max_length=120)
    weather_note: str | None = Field(default=None, max_length=300)
    stops: list[Stop] = Field(min_length=1, max_length=8)
    estimated_cost: float = Field(ge=0)


class Itinerary(BaseModel):
    """The structured plan. Rendering to Markdown/HTML is our job, not the model's."""
    model_config = ConfigDict(extra="forbid")

    destination: str = Field(max_length=200)
    start_date: date | None = None
    end_date: date | None = None
    currency: str = Field(default="INR", min_length=3, max_length=3)
    summary: str = Field(max_length=800)
    days: list[DayPlan] = Field(min_length=1, max_length=14)
    total_estimated_cost: float = Field(ge=0)
    budget: float | None = None
    weather_source: Literal["forecast", "seasonal", "unavailable"] = "unavailable"
    tips: list[str] = Field(default_factory=list, max_length=10)

    @model_validator(mode="after")
    def _consistent(self) -> Itinerary:
        if self.start_date and self.end_date and self.end_date < self.start_date:
            raise ValueError("end_date before start_date")
        days = [d.day for d in self.days]
        if days != list(range(1, len(days) + 1)):
            raise ValueError("days must be numbered 1..n in order")
        return self

    def to_markdown(self) -> str:
        lines = [f"# {self.destination}"]
        if self.start_date and self.end_date:
            lines.append(f"**{self.start_date} to {self.end_date}**  ")
        budget = f" (budget {self.currency} {self.budget:,.0f})" if self.budget else ""
        lines.append(f"Estimated total: {self.currency} {self.total_estimated_cost:,.0f}{budget}")
        lines += ["", self.summary, ""]
        for d in self.days:
            lines.append(f"## Day {d.day}: {d.title}" + (f" ({d.date})" if d.date else ""))
            if d.weather_note:
                lines.append(f"_Weather: {d.weather_note}_")
            for s in d.stops:
                cost = f" · ~{self.currency} {s.estimated_cost:,.0f}" if s.estimated_cost else ""
                lines.append(f"- **{s.slot.title()}: {s.name}**{cost}  \n  {s.description}")
            lines.append(f"\nDay cost: ~{self.currency} {d.estimated_cost:,.0f}\n")
        if self.tips:
            lines.append("## Tips")
            lines += [f"- {t}" for t in self.tips]
        return "\n".join(lines)


# ---------------------------------------------------------------- API I/O


class TripCreate(BaseModel):
    destination: str = Field(min_length=1, max_length=200)
    start_date: date | None = None
    end_date: date | None = None
    budget: float | None = Field(default=None, ge=0)
    currency: str = Field(default="INR", min_length=3, max_length=3)
    interests: list[str] = Field(default_factory=list, max_length=10)
    notes: str = Field(default="", max_length=2000)

    @field_validator("currency")
    @classmethod
    def _upper(cls, v: str) -> str:
        return v.upper()

    @model_validator(mode="after")
    def _dates(self) -> TripCreate:
        if self.start_date and self.end_date:
            if self.end_date < self.start_date:
                raise ValueError("end_date must not be before start_date")
            if (self.end_date - self.start_date).days > 13:
                raise ValueError("trips longer than 14 days are not supported yet")
        return self


class MessageIn(BaseModel):
    content: str = Field(min_length=1, max_length=2000)


class RunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    status: str
    steps: int
    tokens_in: int
    tokens_out: int
    cost_usd: float
    latency_ms: int
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class ItineraryVersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    version: int
    content: dict
    created_at: datetime


class MessageOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    role: str
    content: str
    created_at: datetime


class TripOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    destination: str
    start_date: date | None
    end_date: date | None
    budget: float | None
    currency: str
    interests: list
    status: str
    created_at: datetime
    updated_at: datetime


class TripDetailOut(TripOut):
    latest_itinerary: ItineraryVersionOut | None = None
    messages: list[MessageOut] = []
    latest_run: RunOut | None = None


class UsageOut(BaseModel):
    plan: str
    period: str
    plans_created: int
    plans_limit: int | None
