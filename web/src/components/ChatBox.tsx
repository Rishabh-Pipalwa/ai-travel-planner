"use client";
import { useState } from "react";
import { api, ApiError } from "@/lib/api";
import type { Message } from "@/lib/types";

export function ChatBox({
  tripId,
  messages,
  disabled,
  onSent,
}: {
  tripId: string;
  messages: Message[];
  disabled: boolean;
  onSent: () => void;
}) {
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    const content = text.trim();
    if (!content) return;
    setBusy(true);
    setError(null);
    try {
      await api.sendMessage(tripId, content);
      setText("");
      onSent();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not send.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <section className="card space-y-3">
      <h2 className="font-semibold">Refine the plan</h2>
      <ul className="space-y-2 max-h-80 overflow-y-auto">
        {messages.map((m, i) => (
          <li
            key={i}
            className={`rounded-md px-3 py-2 text-sm whitespace-pre-wrap ${
              m.role === "user" ? "bg-accent/10 ml-8" : "border border-border mr-8"
            }`}
          >
            {m.content}
          </li>
        ))}
      </ul>
      <form onSubmit={send} className="flex gap-2">
        <input
          className="input"
          maxLength={2000}
          placeholder={disabled ? "Wait for the planner to finish…" : "Make day 2 more relaxed, add a sunset boat ride"}
          value={text}
          disabled={disabled || busy}
          onChange={(e) => setText(e.target.value)}
        />
        <button className="btn-primary shrink-0" disabled={disabled || busy || !text.trim()}>
          Send
        </button>
      </form>
      {error && <p className="text-sm text-danger">{error}</p>}
    </section>
  );
}
