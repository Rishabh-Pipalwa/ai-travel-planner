"use client";
import type { Run, Trip, TripCreate, TripDetail, Usage } from "@/lib/types";

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
    public body?: unknown,
  ) {
    super(message);
  }
}

const FRIENDLY: Record<number, string> = {
  401: "You are signed out. Sign in again.",
  402: "You have used this month's free plans. Upgrade to keep planning.",
  404: "Not found.",
  409: "The planner is still working on this trip. Wait for it to finish, then try again.",
  422: "Some fields are invalid. Check the dates and budget.",
  429: "Too many requests. Give it a minute.",
  502: "The planning service is unreachable right now.",
};

async function call<T>(path: string, init?: RequestInit): Promise<T> {
  const res = await fetch(`/api/backend/${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(init?.headers ?? {}) },
    cache: "no-store",
  });
  if (!res.ok) {
    let body: unknown = null;
    try {
      body = await res.json();
    } catch {}
    const detail = (body as { detail?: unknown })?.detail;
    const text =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((d: { msg?: string }) => d.msg).join("; ")
          : FRIENDLY[res.status] ?? `Request failed (${res.status})`;
    throw new ApiError(res.status, FRIENDLY[res.status] ?? text, body);
  }
  if (res.status === 204) return undefined as T;
  return (await res.json()) as T;
}

export const api = {
  listTrips: () => call<Trip[]>("v1/trips"),
  getTrip: (id: string) => call<TripDetail>(`v1/trips/${id}`),
  createTrip: (data: TripCreate) =>
    call<TripDetail>("v1/trips", { method: "POST", body: JSON.stringify(data) }),
  sendMessage: (id: string, content: string) =>
    call<Run>(`v1/trips/${id}/messages`, { method: "POST", body: JSON.stringify({ content }) }),
  usage: () => call<Usage>("v1/me/usage"),
  markdownUrl: (id: string) => `/api/backend/v1/trips/${id}/itinerary.md`,
  eventsUrl: (id: string) => `/api/backend/v1/trips/${id}/events`,
};
