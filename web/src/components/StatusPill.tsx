const LABEL: Record<string, string> = {
  draft: "Draft",
  planning: "Planning…",
  planned: "Planned",
  needs_info: "Needs info",
  failed: "Failed",
};

export function StatusPill({ status }: { status: string }) {
  const tone =
    status === "planned"
      ? "bg-accent/15 text-accent"
      : status === "failed"
        ? "bg-danger/15 text-danger"
        : status === "needs_info"
          ? "bg-warn-bg text-warn-fg"
          : "border border-border text-muted";
  return (
    <span className={`shrink-0 rounded-full px-2 py-0.5 text-xs font-medium ${tone}`}>
      {LABEL[status] ?? status}
    </span>
  );
}
