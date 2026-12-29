"use client";
import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { api, ApiError } from "@/lib/api";
import { TERMINAL, type TripDetail } from "@/lib/types";
import { ItineraryView } from "@/components/ItineraryView";
import { RunProgress } from "@/components/RunProgress";
import { ChatBox } from "@/components/ChatBox";
import { StatusPill } from "@/components/StatusPill";

export function TripView({ id }: { id: string }) {
  const [trip, setTrip] = useState<TripDetail | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [events, setEvents] = useState<string[]>([]);
  const sourceRef = useRef<EventSource | null>(null);

  const load = useCallback(async () => {
    try {
      const t = await api.getTrip(id);
      setTrip(t);
      setError(null);
      return t;
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load this trip.");
      return null;
    }
  }, [id]);

  // Follow the active run over SSE; fall back to polling if the stream breaks.
  const follow = useCallback(() => {
    sourceRef.current?.close();
    setEvents([]);
    const es = new EventSource(api.eventsUrl(id));
    sourceRef.current = es;
    es.addEventListener("step", (e) => setEvents((prev) => [...prev, (e as MessageEvent).data]));
    es.addEventListener("done", () => {
      es.close();
      sourceRef.current = null;
      void load();
    });
    es.onerror = () => {
      es.close();
      sourceRef.current = null;
      const poll = setInterval(async () => {
        const t = await load();
        if (!t || !t.latest_run || TERMINAL.includes(t.latest_run.status)) clearInterval(poll);
      }, 2000);
    };
  }, [id, load]);

  useEffect(() => {
    // Initial data fetch: state updates happen after the request resolves, not synchronously.
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load().then((t) => {
      if (t?.latest_run && !TERMINAL.includes(t.latest_run.status)) follow();
    });
    return () => sourceRef.current?.close();
  }, [load, follow]);

  if (error && !trip) {
    return (
      <div className="space-y-3">
        <p className="text-sm text-danger">{error}</p>
        <Link href="/" className="btn-secondary">
          Back to trips
        </Link>
      </div>
    );
  }
  if (!trip) return <p className="text-sm text-muted">Loading…</p>;

  const run = trip.latest_run;
  const active = !!run && !TERMINAL.includes(run.status);
  const itinerary = trip.latest_itinerary?.content ?? null;

  return (
    <div className="space-y-5">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <Link href="/" className="text-xs text-muted hover:underline">
            ← All trips
          </Link>
          <h1 className="text-2xl font-semibold">{trip.destination}</h1>
          <p className="text-sm text-muted">
            {trip.start_date && trip.end_date ? `${trip.start_date} → ${trip.end_date}` : "Dates not set"}
            {trip.budget ? ` · budget ${trip.currency} ${trip.budget.toLocaleString()}` : ""}
            {trip.interests.length ? ` · ${trip.interests.join(", ")}` : ""}
          </p>
        </div>
        <div className="flex items-center gap-2">
          <StatusPill status={trip.status} />
          {itinerary && (
            <a href={api.markdownUrl(trip.id)} download className="btn-secondary !py-1">
              Download Markdown
            </a>
          )}
        </div>
      </div>

      {active && <RunProgress events={events} />}

      {run && run.status === "failed" && (
        <div className="card border-danger/40 text-sm">
          <div className="font-medium text-danger">Planning failed</div>
          <div className="text-muted mt-1 break-words">{run.error ?? "Unknown error"}</div>
          <div className="text-muted mt-1">Send a message below to try again.</div>
        </div>
      )}
      {run && run.status === "timed_out" && (
        <div className="card border-danger/40 text-sm text-muted">
          The planner took too long. Try a shorter trip or fewer interests.
        </div>
      )}
      {trip.status === "needs_info" && !active && (
        <div className="rounded-md bg-warn-bg px-3 py-2 text-sm text-warn-fg">
          The planner needs one more detail. Answer in the chat below.
        </div>
      )}

      {itinerary && (
        <ItineraryView itinerary={itinerary} version={trip.latest_itinerary!.version} />
      )}

      <ChatBox
        tripId={trip.id}
        messages={trip.messages}
        disabled={active}
        onSent={() => {
          void load();
          follow();
        }}
      />
    </div>
  );
}
