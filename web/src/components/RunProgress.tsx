const LABELS: Record<string, string> = {
  "llm.response": "Thinking",
  "tool.ok:get_weather": "Checked the forecast",
  "tool.ok:find_places": "Found places",
  "tool.ok:travel_matrix": "Checked travel times",
  "tool.ok:convert_currency": "Converted currency",
  "terminal.submit_ok": "Plan ready",
  "terminal.ask_user": "Needs a detail from you",
};

function label(event: string): string {
  if (LABELS[event]) return LABELS[event];
  if (event.startsWith("tool.error")) return "A lookup failed, adjusting";
  if (event.startsWith("terminal.submit_rejected")) return "Fixing the plan format";
  if (event === "llm.response") return "Thinking";
  return event;
}

export function RunProgress({ events }: { events: string[] }) {
  // Backend only sends event names; tool names ride along in the trace. Collapse repeats.
  const steps = events.map(label).filter((l, i, arr) => i === 0 || arr[i - 1] !== l);
  return (
    <div className="card">
      <div className="flex items-center gap-2 text-sm font-medium">
        <span className="h-2 w-2 animate-pulse rounded-full bg-accent" />
        Planning your trip…
      </div>
      <ol className="mt-2 space-y-1 text-sm text-muted">
        {steps.length === 0 && <li>Starting</li>}
        {steps.map((s, i) => (
          <li key={i}>{s}</li>
        ))}
      </ol>
      <p className="mt-2 text-xs text-muted">Usually 30 to 90 seconds.</p>
    </div>
  );
}
