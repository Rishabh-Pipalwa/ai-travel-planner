import type { Itinerary } from "@/lib/types";

const money = (n: number, c: string) => `${c} ${Math.round(n).toLocaleString()}`;

export function ItineraryView({ itinerary, version }: { itinerary: Itinerary; version: number }) {
  const over = itinerary.budget != null && itinerary.total_estimated_cost > itinerary.budget;
  return (
    <section className="space-y-4">
      <div className="card space-y-2">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 className="text-lg font-semibold">Your plan</h2>
          <span className="text-xs text-muted">version {version}</span>
        </div>
        <p className="text-sm">{itinerary.summary}</p>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          <span>
            Estimated total:{" "}
            <strong className={over ? "text-danger" : ""}>
              {money(itinerary.total_estimated_cost, itinerary.currency)}
            </strong>
            {itinerary.budget != null && (
              <span className="text-muted"> of {money(itinerary.budget, itinerary.currency)}</span>
            )}
          </span>
          <span className="text-muted">
            Weather:{" "}
            {itinerary.weather_source === "forecast"
              ? "live forecast"
              : itinerary.weather_source === "seasonal"
                ? "seasonal averages (no forecast yet)"
                : "unavailable"}
          </span>
        </div>
      </div>

      {itinerary.days.map((d) => (
        <article key={d.day} className="card space-y-3">
          <header>
            <div className="text-xs text-muted">
              Day {d.day}
              {d.date ? ` · ${d.date}` : ""}
              {d.weather_note ? ` · ${d.weather_note}` : ""}
            </div>
            <h3 className="font-semibold">{d.title}</h3>
          </header>
          <ul className="space-y-3">
            {d.stops.map((s, i) => (
              <li key={i} className="grid grid-cols-[76px_1fr] gap-3 text-sm">
                <div className="text-xs font-medium uppercase tracking-wide text-muted pt-0.5">
                  {s.slot}
                </div>
                <div className="min-w-0">
                  <div className="font-medium flex flex-wrap items-baseline gap-x-2">
                    <span>{s.name}</span>
                    {s.estimated_cost > 0 && (
                      <span className="text-xs text-muted">
                        ~{money(s.estimated_cost, itinerary.currency)}
                      </span>
                    )}
                    {s.lat != null && s.lon != null && (
                      <a
                        className="text-xs text-accent hover:underline"
                        target="_blank"
                        rel="noreferrer"
                        href={`https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(s.name)}&center=${s.lat},${s.lon}`}
                      >
                        map
                      </a>
                    )}
                  </div>
                  <p className="text-muted">{s.description}</p>
                </div>
              </li>
            ))}
          </ul>
          <footer className="text-xs text-muted">Day estimate: {money(d.estimated_cost, itinerary.currency)}</footer>
        </article>
      ))}

      {itinerary.tips.length > 0 && (
        <div className="card">
          <h3 className="font-semibold mb-1">Tips</h3>
          <ul className="list-disc pl-5 text-sm space-y-1">
            {itinerary.tips.map((t, i) => (
              <li key={i}>{t}</li>
            ))}
          </ul>
        </div>
      )}
    </section>
  );
}
