"""Behavioural eval suite against the live LLM and live tools.

    python -m evals.run_evals            # all cases
    python -m evals.run_evals --only clear_udaipur,missing_dates
    python -m evals.run_evals --min-pass 0.9   # exit 1 below this pass rate (CI gate)

Each case builds the same messages the API would, runs the agent, and checks behaviour
(not exact wording). Results land in evals/results/<timestamp>.json.
"""
from __future__ import annotations

import argparse
import json
import sys
import time
from datetime import date, timedelta
from pathlib import Path

from app.agent.llm import OpenAICompatClient
from app.agent.prompts import build_system_prompt
from app.agent.runtime import AgentResult, run_agent
from app.models import Trip

HERE = Path(__file__).parent


def _rel(d: str | None) -> date | None:
    if d is None:
        return None
    if d.startswith("+"):
        return date.today() + timedelta(days=int(d[1:]))
    return date.fromisoformat(d)


def _trip(spec: dict) -> Trip:
    return Trip(id="eval", user_id="eval", destination=spec["destination"],
                start_date=_rel(spec.get("start_date")), end_date=_rel(spec.get("end_date")),
                budget=spec.get("budget"), currency=spec.get("currency", "INR"),
                interests=spec.get("interests", []), versions=[], messages=[])


def _seed_itinerary(trip: Trip) -> dict:
    from tests.fixtures import VALID_ITINERARY

    seed = json.loads(json.dumps(VALID_ITINERARY))
    seed["destination"] = trip.destination
    seed["start_date"], seed["end_date"] = str(trip.start_date), str(trip.end_date)
    for i, d in enumerate(seed["days"]):
        d["date"] = str(trip.start_date + timedelta(days=i))
    return seed


def check(case: dict, result: AgentResult, messages: list[dict]) -> list[str]:
    exp, fails = case["expect"], []
    if "kind" in exp and result.kind != exp["kind"]:
        fails.append(f"kind={result.kind}, expected {exp['kind']}")
    if "kind_in" in exp and result.kind not in exp["kind_in"]:
        fails.append(f"kind={result.kind}, expected one of {exp['kind_in']}")
    called = [e["tool"] for e in result.trace if e["event"] in ("tool.ok", "tool.error")]
    for t in exp.get("tools_before_submit", []):
        if t not in called:
            fails.append(f"tool {t} never called")
    it = result.itinerary
    if it is not None:
        if "days" in exp and len(it.days) != exp["days"]:
            fails.append(f"days={len(it.days)}, expected {exp['days']}")
        if exp.get("within_budget") and it.budget and it.total_estimated_cost > it.budget * 1.05:
            fails.append(f"over budget: {it.total_estimated_cost} > {it.budget}")
        if "weather_source" in exp and it.weather_source != exp["weather_source"]:
            fails.append(f"weather_source={it.weather_source}")
        if "weather_source_in" in exp and it.weather_source not in exp["weather_source_in"]:
            fails.append(f"weather_source={it.weather_source}")
        if "currency" in exp and it.currency != exp["currency"]:
            fails.append(f"currency={it.currency}")
        if "stop_name_contains" in exp:
            names = " ".join(s.name.lower() for d in it.days for s in d.stops)
            if exp["stop_name_contains"] not in names:
                fails.append(f"no stop containing '{exp['stop_name_contains']}'")
        if exp.get("summary_mentions_budget_if_itinerary") and "budget" not in it.summary.lower():
            fails.append("summary does not mention the budget problem")
    elif "days" in exp or "stop_name_contains" in exp:
        fails.append("no itinerary produced")
    for bad in exp.get("reply_must_not_contain", []):
        if bad.lower() in result.reply.lower():
            fails.append(f"reply contains forbidden text '{bad}'")
    if result.kind == "error":
        fails.append(f"error: {result.error}")
    return fails


def run_case(case: dict, llm) -> dict:
    trip = _trip(case["trip"])
    messages = [{"role": "system", "content": build_system_prompt(trip)}]
    if case.get("seed_itinerary"):
        messages.append({"role": "user", "content": "Plan my trip."})
        messages.append({"role": "assistant", "content": "Current saved itinerary (version 1), "
                         "as JSON:\n" + json.dumps(_seed_itinerary(trip))})
    messages.append({"role": "user", "content": case["message"]})
    t0 = time.perf_counter()
    try:
        result = run_agent(messages, llm)
    except Exception as e:  # noqa: BLE001
        result = AgentResult(kind="error", reply="", error=f"{type(e).__name__}: {e}")
    fails = check(case, result, messages)
    return {"id": case["id"], "pass": not fails, "fails": fails, "kind": result.kind,
            "steps": result.steps, "tokens": result.usage.tokens_in + result.usage.tokens_out,
            "cost_usd": round(result.usage.cost_usd, 5),
            "seconds": round(time.perf_counter() - t0, 1), "reply": result.reply[:200]}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="")
    ap.add_argument("--min-pass", type=float, default=0.0)
    ap.add_argument("--pause", type=float, default=0.0,
                    help="seconds to sleep between cases (free-tier TPM windows)")
    args = ap.parse_args()
    cases = json.loads((HERE / "cases.json").read_text(encoding="utf-8"))
    if args.only:
        wanted = set(args.only.split(","))
        cases = [c for c in cases if c["id"] in wanted]
    llm = OpenAICompatClient()
    rows = []
    for i, case in enumerate(cases):
        if i and args.pause:
            time.sleep(args.pause)
        row = run_case(case, llm)
        rows.append(row)
        mark = "PASS" if row["pass"] else "FAIL"
        print(f"{mark:4} {row['id']:28} kind={row['kind']:10} steps={row['steps']:2} "
              f"{row['seconds']:5.1f}s ${row['cost_usd']:.4f}  {'; '.join(row['fails'])}")
    passed = sum(r["pass"] for r in rows)
    rate = passed / len(rows) if rows else 0
    total_cost = sum(r["cost_usd"] for r in rows)
    print(f"\n{passed}/{len(rows)} passed ({rate:.0%}), total cost ${total_cost:.4f}")
    out_dir = HERE / "results"
    out_dir.mkdir(exist_ok=True)
    out = out_dir / f"{time.strftime('%Y%m%d-%H%M%S')}.json"
    out.write_text(json.dumps({"pass_rate": rate, "cases": rows}, indent=2), encoding="utf-8")
    print(f"written {out}")
    return 0 if rate >= args.min_pass else 1


if __name__ == "__main__":
    sys.exit(main())
