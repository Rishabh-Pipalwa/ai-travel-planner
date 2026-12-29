/** Server-side configuration. NEXT_PUBLIC_* values are also visible to the browser. */
export const BACKEND_URL = (process.env.BACKEND_URL ?? "http://localhost:8000").replace(/\/$/, "");

/** "dev" = trusted email cookie -> X-User-Email header; "clerk" = Clerk session JWT -> Bearer. */
export const AUTH_MODE: "dev" | "clerk" =
  process.env.NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY ? "clerk" : "dev";

export const DEV_EMAIL_COOKIE = "tp_email";
