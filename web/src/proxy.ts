import { NextResponse, type NextFetchEvent, type NextRequest } from "next/server";
import { AUTH_MODE, DEV_EMAIL_COOKIE } from "@/lib/config";

const PUBLIC = [
  /^\/sign-in/,
  /^\/sign-up/,
  /^\/privacy/,
  /^\/terms/,
  /^\/api\/session/,
  /^\/_next/,
  /^\/favicon/,
];

/**
 * Optimistic auth gate. Clerk mode delegates to clerkMiddleware; dev mode checks the
 * email cookie. The backend proxy route re-checks auth on every request regardless.
 */
export async function proxy(req: NextRequest, ev: NextFetchEvent) {
  if (AUTH_MODE === "clerk") {
    const { clerkMiddleware, createRouteMatcher } = await import("@clerk/nextjs/server");
    const isPublic = createRouteMatcher(["/sign-in(.*)", "/sign-up(.*)", "/privacy", "/terms"]);
    return clerkMiddleware(async (auth, request) => {
      if (!isPublic(request)) await auth.protect();
    })(req, ev);
  }
  const { pathname } = req.nextUrl;
  if (PUBLIC.some((re) => re.test(pathname))) return NextResponse.next();
  if (!req.cookies.get(DEV_EMAIL_COOKIE)?.value) {
    if (pathname.startsWith("/api/")) {
      return Response.json({ detail: "not signed in" }, { status: 401 });
    }
    const url = req.nextUrl.clone();
    url.pathname = "/sign-in";
    url.searchParams.set("next", pathname);
    return NextResponse.redirect(url);
  }
  return NextResponse.next();
}

export const config = {
  matcher: ["/((?!_next/static|_next/image|favicon.ico|.*\\.(?:png|svg|jpg|ico)).*)"],
};
