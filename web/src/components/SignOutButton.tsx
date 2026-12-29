"use client";
import { useRouter } from "next/navigation";
import { useClerk } from "@clerk/nextjs";

function ClerkSignOut() {
  const { signOut } = useClerk();
  return (
    <button className="btn-secondary !py-1" onClick={() => signOut({ redirectUrl: "/sign-in" })}>
      Sign out
    </button>
  );
}

function DevSignOut() {
  const router = useRouter();
  return (
    <button
      className="btn-secondary !py-1"
      onClick={async () => {
        await fetch("/api/session", { method: "DELETE" });
        router.push("/sign-in");
        router.refresh();
      }}
    >
      Sign out
    </button>
  );
}

export function SignOutButton({ mode }: { mode: "dev" | "clerk" }) {
  return mode === "clerk" ? <ClerkSignOut /> : <DevSignOut />;
}
