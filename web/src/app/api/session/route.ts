import { cookies } from "next/headers";
import { AUTH_MODE, DEV_EMAIL_COOKIE } from "@/lib/config";

/** Dev-mode sign in: store the email in an httpOnly cookie. Clerk mode never uses this. */
export async function POST(req: Request) {
  if (AUTH_MODE !== "dev") {
    return Response.json({ detail: "dev sign-in disabled" }, { status: 404 });
  }
  const { email } = (await req.json().catch(() => ({}))) as { email?: string };
  const clean = (email ?? "").trim().toLowerCase();
  if (!/^[^@\s]+@[^@\s]+\.[^@\s]+$/.test(clean)) {
    return Response.json({ detail: "enter a valid email" }, { status: 400 });
  }
  (await cookies()).set(DEV_EMAIL_COOKIE, clean, {
    httpOnly: true,
    sameSite: "lax",
    secure: process.env.NODE_ENV === "production",
    path: "/",
    maxAge: 60 * 60 * 24 * 30,
  });
  return Response.json({ email: clean });
}

export async function DELETE() {
  (await cookies()).delete(DEV_EMAIL_COOKIE);
  return new Response(null, { status: 204 });
}
