import { Suspense } from "react";
import { AUTH_MODE } from "@/lib/config";
import { DevSignInForm } from "@/components/DevSignInForm";

export default async function SignInPage() {
  if (AUTH_MODE === "clerk") {
    const { SignIn } = await import("@clerk/nextjs");
    return (
      <div className="flex justify-center py-8">
        <SignIn />
      </div>
    );
  }
  return (
    <div className="mx-auto max-w-sm">
      <h1 className="text-xl font-semibold mb-1">Sign in</h1>
      <p className="text-sm text-muted mb-4">
        Development mode: enter any email to get a workspace. Production uses Clerk.
      </p>
      <Suspense fallback={null}>
        <DevSignInForm />
      </Suspense>
    </div>
  );
}
