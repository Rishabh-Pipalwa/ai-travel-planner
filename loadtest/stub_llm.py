"""Tiny OpenAI-compatible stub for load tests. No external dependencies.

Answers every POST /v1/chat/completions with a canned `submit_itinerary` tool call, so a trip
run finishes in one agent step without touching Gemini/Groq or any data tool. Point the API at
it with:

    LLM_PRIMARY_BASE_URL=http://127.0.0.1:8089/v1  LLM_PRIMARY_API_KEY=stub

Options (env): STUB_PORT (8089), STUB_LATENCY_MS (0): sleep per request to imitate model time.

    python loadtest/stub_llm.py
"""
from __future__ import annotations

import json
import os
import sys
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("STUB_PORT", "8089"))
LATENCY_MS = int(os.environ.get("STUB_LATENCY_MS", "0"))

ITINERARY = {
    "destination": "Udaipur", "start_date": "2026-10-25", "end_date": "2026-10-27",
    "currency": "INR", "summary": "Three relaxed days of palaces, lakes and street food.",
    "weather_source": "forecast", "budget": 15000, "total_estimated_cost": 11500,
    "tips": ["Carry cash for street food stalls."],
    "days": [
        {"day": 1, "date": "2026-10-25", "title": "Old city and City Palace",
         "weather_note": "33C, dry", "estimated_cost": 4000,
         "stops": [{"name": "City Palace", "slot": "morning", "description": "Royal complex.",
                    "lat": 24.576, "lon": 73.683, "estimated_cost": 300},
                   {"name": "Jagdish Temple", "slot": "afternoon", "description": "Temple.",
                    "estimated_cost": 0},
                   {"name": "Lake Pichola boat ride", "slot": "evening",
                    "description": "Sunset boat ride.", "estimated_cost": 700}]},
        {"day": 2, "date": "2026-10-26", "title": "Lakes and gardens", "estimated_cost": 3500,
         "stops": [{"name": "Saheliyon ki Bari", "slot": "morning", "description": "Gardens.",
                    "estimated_cost": 50}]},
        {"day": 3, "date": "2026-10-27", "title": "Street food trail", "estimated_cost": 4000,
         "stops": [{"name": "Bapu Bazaar", "slot": "morning", "description": "Markets.",
                    "estimated_cost": 500}]},
    ],
}


def canned_response(model: str) -> dict:
    args = json.dumps({"itinerary": ITINERARY, "reply": "Here is your Udaipur plan."})
    return {
        "id": f"chatcmpl-{uuid.uuid4().hex[:12]}", "object": "chat.completion",
        "created": int(time.time()), "model": model,
        "choices": [{"index": 0, "finish_reason": "tool_calls", "message": {
            "role": "assistant", "content": None,
            "tool_calls": [{"id": f"call_{uuid.uuid4().hex[:8]}", "type": "function",
                            "function": {"name": "submit_itinerary", "arguments": args}}]}}],
        "usage": {"prompt_tokens": 1800, "completion_tokens": 450, "total_tokens": 2250},
    }


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *_):  # keep the console quiet under load
        pass

    def _json(self, status: int, body: dict) -> None:
        raw = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self._json(200, {"status": "ok", "stub": "llm"})

    def do_POST(self):
        if not self.path.endswith("/chat/completions"):
            self._json(404, {"error": {"message": f"unknown path {self.path}"}})
            return
        length = int(self.headers.get("Content-Length") or 0)
        try:
            req = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json(400, {"error": {"message": "invalid JSON"}})
            return
        if LATENCY_MS:
            time.sleep(LATENCY_MS / 1000)
        self._json(200, canned_response(str(req.get("model", "stub-model"))))


def main() -> None:
    server = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print(f"stub LLM listening on http://127.0.0.1:{PORT}/v1 (latency {LATENCY_MS} ms)",
          file=sys.stderr, flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
