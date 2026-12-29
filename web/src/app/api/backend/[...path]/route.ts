import type { NextRequest } from "next/server";
import { backendAuthHeaders } from "@/lib/auth.server";
import { BACKEND_URL } from "@/lib/config";

/**
 * Same-origin proxy to the FastAPI backend. The browser never sees backend credentials
 * or the backend URL; auth is attached here from the session. Streams SSE bodies through.
 */
async function forward(req: NextRequest, path: string[]) {
  const auth = await backendAuthHeaders();
  if (!auth) {
    return Response.json({ detail: "not signed in" }, { status: 401 });
  }
  const url = new URL(`${BACKEND_URL}/${path.join("/")}`);
  url.search = req.nextUrl.search;
  const headers: Record<string, string> = { ...auth, Accept: req.headers.get("accept") ?? "*/*" };
  const contentType = req.headers.get("content-type");
  if (contentType) headers["Content-Type"] = contentType;

  let upstream: Response;
  try {
    upstream = await fetch(url, {
      method: req.method,
      headers,
      body: req.method === "GET" || req.method === "HEAD" ? undefined : await req.text(),
      cache: "no-store",
      signal: req.signal,
    });
  } catch {
    return Response.json({ detail: "backend unreachable" }, { status: 502 });
  }

  const out = new Headers();
  for (const name of ["content-type", "cache-control", "x-request-id"]) {
    const v = upstream.headers.get(name);
    if (v) out.set(name, v);
  }
  if (upstream.headers.get("content-type")?.includes("text/event-stream")) {
    out.set("Cache-Control", "no-cache, no-transform");
    out.set("X-Accel-Buffering", "no");
  }
  return new Response(upstream.body, { status: upstream.status, headers: out });
}

type Ctx = { params: Promise<{ path: string[] }> };

export async function GET(req: NextRequest, ctx: Ctx) {
  return forward(req, (await ctx.params).path);
}
export async function POST(req: NextRequest, ctx: Ctx) {
  return forward(req, (await ctx.params).path);
}
export async function DELETE(req: NextRequest, ctx: Ctx) {
  return forward(req, (await ctx.params).path);
}
