import "server-only";
import { cookies } from "next/headers";
import { AUTH_MODE, DEV_EMAIL_COOKIE } from "@/lib/config";

/**
 * Headers that authenticate the current browser user against the FastAPI backend.
 * Returns null when nobody is signed in.
 */
export async function backendAuthHeaders(): Promise<Record<string, string> | null> {
  if (AUTH_MODE === "clerk") {
    const { auth } = await import("@clerk/nextjs/server");
    const token = await (await auth()).getToken();
    return token ? { Authorization: `Bearer ${token}` } : null;
  }
  const email = (await cookies()).get(DEV_EMAIL_COOKIE)?.value;
  return email ? { "X-User-Email": email } : null;
}

export async function currentEmail(): Promise<string | null> {
  if (AUTH_MODE === "clerk") {
    const { currentUser } = await import("@clerk/nextjs/server");
    const user = await currentUser();
    return user?.primaryEmailAddress?.emailAddress ?? null;
  }
  return (await cookies()).get(DEV_EMAIL_COOKIE)?.value ?? null;
}
