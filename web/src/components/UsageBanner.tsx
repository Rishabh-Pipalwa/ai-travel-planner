import type { Usage } from "@/lib/types";

export function UsageBanner({ usage }: { usage: Usage }) {
  if (usage.plans_limit == null) {
    return (
      <p className="text-xs text-muted">
        {usage.plan} plan · {usage.plans_created} trips this month
      </p>
    );
  }
  const left = Math.max(usage.plans_limit - usage.plans_created, 0);
  const exhausted = left === 0;
  return (
    <div
      className={`rounded-md px-3 py-2 text-sm ${
        exhausted ? "bg-warn-bg text-warn-fg" : "border border-border text-muted"
      }`}
    >
      {exhausted
        ? `You have used all ${usage.plans_limit} free trips for ${usage.period}. Upgrade to keep planning.`
        : `${left} of ${usage.plans_limit} free trips left this month.`}
    </div>
  );
}
