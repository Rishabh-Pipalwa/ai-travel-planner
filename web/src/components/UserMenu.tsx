import { AUTH_MODE } from "@/lib/config";
import { currentEmail } from "@/lib/auth.server";
import { SignOutButton } from "@/components/SignOutButton";

/** Server component: reads the session, so it is rendered inside a Suspense boundary. */
export async function UserMenu() {
  const email = await currentEmail();
  if (!email) return null;
  return (
    <div className="flex items-center gap-3 text-sm text-muted">
      <span className="hidden sm:inline truncate max-w-[200px]">{email}</span>
      <SignOutButton mode={AUTH_MODE} />
    </div>
  );
}
