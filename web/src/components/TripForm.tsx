"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";

const CURRENCIES = ["INR", "USD", "EUR", "GBP", "AED", "SGD", "THB"];

export function TripForm() {
  const router = useRouter();
  const [form, setForm] = useState({
    destination: "",
    start_date: "",
    end_date: "",
    budget: "",
    currency: "INR",
    interests: "",
    notes: "",
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  function set<K extends keyof typeof form>(key: K, value: string) {
    setForm((f) => ({ ...f, [key]: value }));
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    if (form.start_date && form.end_date && form.end_date < form.start_date) {
      setError("End date is before the start date.");
      return;
    }
    setBusy(true);
    try {
      const trip = await api.createTrip({
        destination: form.destination.trim(),
        start_date: form.start_date || undefined,
        end_date: form.end_date || undefined,
        budget: form.budget ? Number(form.budget) : undefined,
        currency: form.currency,
        interests: form.interests
          .split(",")
          .map((s) => s.trim())
          .filter(Boolean)
          .slice(0, 10),
        notes: form.notes.trim(),
      });
      router.push(`/trips/${trip.id}`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not create the trip.");
      setBusy(false);
    }
  }

  return (
    <form onSubmit={submit} className="card space-y-4">
      <div>
        <label className="label" htmlFor="destination">
          Destination
        </label>
        <input
          id="destination"
          className="input"
          required
          maxLength={200}
          placeholder="Udaipur"
          value={form.destination}
          onChange={(e) => set("destination", e.target.value)}
        />
      </div>
      <div className="grid grid-cols-2 gap-3">
        <div>
          <label className="label" htmlFor="start">
            Start date
          </label>
          <input
            id="start"
            type="date"
            className="input"
            value={form.start_date}
            onChange={(e) => set("start_date", e.target.value)}
          />
        </div>
        <div>
          <label className="label" htmlFor="end">
            End date
          </label>
          <input
            id="end"
            type="date"
            className="input"
            min={form.start_date || undefined}
            value={form.end_date}
            onChange={(e) => set("end_date", e.target.value)}
          />
        </div>
      </div>
      <div className="grid grid-cols-[1fr_auto] gap-3">
        <div>
          <label className="label" htmlFor="budget">
            Budget (optional)
          </label>
          <input
            id="budget"
            type="number"
            min={0}
            step={100}
            className="input"
            placeholder="15000"
            value={form.budget}
            onChange={(e) => set("budget", e.target.value)}
          />
        </div>
        <div>
          <label className="label" htmlFor="currency">
            Currency
          </label>
          <select
            id="currency"
            className="input"
            value={form.currency}
            onChange={(e) => set("currency", e.target.value)}
          >
            {CURRENCIES.map((c) => (
              <option key={c}>{c}</option>
            ))}
          </select>
        </div>
      </div>
      <div>
        <label className="label" htmlFor="interests">
          Interests (comma separated)
        </label>
        <input
          id="interests"
          className="input"
          placeholder="history, street food, sunsets"
          value={form.interests}
          onChange={(e) => set("interests", e.target.value)}
        />
      </div>
      <div>
        <label className="label" htmlFor="notes">
          Anything else
        </label>
        <textarea
          id="notes"
          className="input min-h-20"
          maxLength={2000}
          placeholder="Travelling with parents, prefer a slow pace, vegetarian food."
          value={form.notes}
          onChange={(e) => set("notes", e.target.value)}
        />
      </div>
      {error && <p className="text-sm text-danger">{error}</p>}
      <button className="btn-primary w-full" disabled={busy}>
        {busy ? "Starting the planner…" : "Plan my trip"}
      </button>
    </form>
  );
}
