/** Mirrors app/schemas.py in the backend. */

export type Slot = "morning" | "afternoon" | "evening";

export interface Stop {
  name: string;
  slot: Slot;
  description: string;
  category: string;
  lat: number | null;
  lon: number | null;
  estimated_cost: number;
  duration_minutes: number;
}

export interface DayPlan {
  day: number;
  date: string | null;
  title: string;
  weather_note: string | null;
  stops: Stop[];
  estimated_cost: number;
}

export interface Itinerary {
  destination: string;
  start_date: string | null;
  end_date: string | null;
  currency: string;
  summary: string;
  days: DayPlan[];
  total_estimated_cost: number;
  budget: number | null;
  weather_source: "forecast" | "seasonal" | "unavailable";
  tips: string[];
}

export type RunStatus = "queued" | "running" | "succeeded" | "failed" | "timed_out";
export type TripStatus = "draft" | "planning" | "planned" | "needs_info" | "failed";

export interface Run {
  id: string;
  status: RunStatus;
  steps: number;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  latency_ms: number;
  error: string | null;
  created_at: string;
  finished_at: string | null;
}

export interface Message {
  role: "user" | "assistant";
  content: string;
  created_at: string;
}

export interface Trip {
  id: string;
  destination: string;
  start_date: string | null;
  end_date: string | null;
  budget: number | null;
  currency: string;
  interests: string[];
  status: TripStatus;
  created_at: string;
  updated_at: string;
}

export interface TripDetail extends Trip {
  latest_itinerary: { version: number; content: Itinerary; created_at: string } | null;
  messages: Message[];
  latest_run: Run | null;
}

export interface Usage {
  plan: string;
  period: string;
  plans_created: number;
  plans_limit: number | null;
}

export interface TripCreate {
  destination: string;
  start_date?: string;
  end_date?: string;
  budget?: number;
  currency: string;
  interests: string[];
  notes: string;
}

export const TERMINAL: RunStatus[] = ["succeeded", "failed", "timed_out"];
