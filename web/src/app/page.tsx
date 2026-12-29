"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Trip, Usage } from "@/lib/types";
import { UsageBanner } from "@/components/UsageBanner";
import { StatusPill } from "@/components/StatusPill";

export default function TripsPage() {
  const [trips, setTrips] = useState<Trip[] | null>(null);
  const [usage, setUsage] = useState<Usage | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.listTrips(), api.usage()])
      .then(([t, u]) => {
        setTrips(t);
        setUsage(u);
      })
      .catch((e: unknown) => setError(e instanceof ApiError ? e.message : "Could not load trips"));
  }, []);

  const quotaReached =
    usage?.plans_limit != null && usage.plans_created >= usage.plans_limit;

  return (
    <div className="space-y-5">
      <div className="flex items-center justify-between gap-3">
        <h1 className="text-2xl font-semibold">Your trips</h1>
        <Link
          href="/trips/new"
          className={`btn-primary ${quotaReached ? "pointer-events-none opacity-50" : ""}`}
          aria-disabled={quotaReached}
        >
          New trip
        </Link>
      </div>
      {usage && <UsageBanner usage={usage} />}
      {error && <p className="text-sm text-danger">{error}</p>}
      {trips === null && !error && <p className="text-sm text-muted">Loading…</p>}
      {trips && trips.length === 0 && (
        <div className="card text-sm text-muted">
          No trips yet. Describe one and the planner will check real weather and places.
        </div>
      )}
      {trips && trips.length > 0 && (
        <ul className="space-y-2">
          {trips.map((t) => (
            <li key={t.id}>
              <Link href={`/trips/${t.id}`} className="card flex items-center justify-between gap-3 hover:border-accent">
                <div className="min-w-0">
                  <div className="font-medium truncate">{t.destination}</div>
                  <div className="text-xs text-muted">
                    {t.start_date && t.end_date ? `${t.start_date} → ${t.end_date}` : "Dates not set"}
                    {t.budget ? ` · ${t.currency} ${t.budget.toLocaleString()}` : ""}
                  </div>
                </div>
                <StatusPill status={t.status} />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
