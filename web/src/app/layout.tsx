import type { Metadata } from "next";
import { Suspense, type ReactNode } from "react";
import { Geist } from "next/font/google";
import Link from "next/link";
import "./globals.css";
import { AUTH_MODE } from "@/lib/config";
import { UserMenu } from "@/components/UserMenu";

const geist = Geist({ variable: "--font-geist-sans", subsets: ["latin"] });

export const metadata: Metadata = {
  title: "Travel Planner",
  description: "Describe a trip, get a grounded day-by-day plan, refine it in chat.",
};

function Shell({ children }: { children: ReactNode }) {
  return (
    <html lang="en" className={`${geist.variable} h-full antialiased`}>
      <body className="min-h-full flex flex-col bg-background text-foreground">
        <header className="border-b border-border">
          <div className="mx-auto flex w-full max-w-3xl items-center justify-between gap-3 px-4 py-3">
            <Link href="/" className="font-semibold tracking-tight">
              Travel Planner
            </Link>
            <Suspense fallback={null}>
              <UserMenu />
            </Suspense>
          </div>
        </header>
        <main className="mx-auto w-full max-w-3xl flex-1 px-4 py-6">{children}</main>
        <footer className="border-t border-border">
          <nav
            aria-label="Legal"
            className="mx-auto flex w-full max-w-3xl flex-wrap items-center gap-x-4 gap-y-1 px-4 py-3 text-xs text-muted"
          >
            <span>&copy; Travel Planner</span>
            <Link href="/privacy" className="hover:underline">
              Privacy
            </Link>
            <Link href="/terms" className="hover:underline">
              Terms
            </Link>
          </nav>
        </footer>
      </body>
    </html>
  );
}

export default async function RootLayout({ children }: { children: ReactNode }) {
  if (AUTH_MODE === "clerk") {
    const { ClerkProvider } = await import("@clerk/nextjs");
    return (
      <ClerkProvider>
        <Shell>{children}</Shell>
      </ClerkProvider>
    );
  }
  return <Shell>{children}</Shell>;
}
