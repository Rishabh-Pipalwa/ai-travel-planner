from __future__ import annotations

from app.agent.tools.base import ToolError, ToolSpec, http
from app.cache import cache
from app.config import settings


def convert_currency(amount: float, from_currency: str, to_currency: str) -> dict:
    src, dst = from_currency.upper().strip(), to_currency.upper().strip()
    if src == dst:
        return {"amount": amount, "from": src, "to": dst, "converted": amount, "rate": 1.0}
    key = f"fx:{src}"
    rates = cache.get(key)
    if not rates:
        r = http().get(f"{settings.fx_api_url}/{src}")
        r.raise_for_status()
        data = r.json()
        rates = data.get("rates")
        if not rates:
            raise ToolError(f"no exchange rates for {src}")
        cache.set(key, rates, ttl=24 * 3600)
    if dst not in rates:
        raise ToolError(f"unknown currency {dst}")
    rate = float(rates[dst])
    return {"amount": amount, "from": src, "to": dst, "converted": round(amount * rate, 2),
            "rate": rate}


SPEC = ToolSpec(
    name="convert_currency",
    description="Convert an amount between ISO currency codes using daily exchange rates.",
    parameters={"type": "object", "properties": {
        "amount": {"type": "number"}, "from_currency": {"type": "string"},
        "to_currency": {"type": "string"}},
        "required": ["amount", "from_currency", "to_currency"]},
    fn=convert_currency,
)
