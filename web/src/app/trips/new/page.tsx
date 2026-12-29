import { TripForm } from "@/components/TripForm";

export default function NewTripPage() {
  return (
    <div className="space-y-4">
      <div>
        <h1 className="text-2xl font-semibold">Plan a trip</h1>
        <p className="text-sm text-muted">
          Give the destination and dates. The planner checks the forecast, finds places, and
          builds a day-by-day plan within your budget.
        </p>
      </div>
      <TripForm />
    </div>
  );
}
