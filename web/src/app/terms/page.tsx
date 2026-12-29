import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Terms of Service · Travel Planner" };

const LAST_UPDATED = "19 October 2026";

/** Placeholder terms. Replace the bracketed items and have counsel review before launch. */
export default function TermsPage() {
  return (
    <article className="prose-sm max-w-none space-y-5">
      <header>
        <h1 className="text-2xl font-semibold">Terms of Service</h1>
        <p className="text-sm text-muted">Last updated {LAST_UPDATED} · Draft, not yet reviewed by counsel</p>
      </header>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">The service</h2>
        <p>
          Travel Planner generates suggested itineraries with an AI model using public weather,
          places and routing data. Plans are suggestions, not bookings: we do not reserve
          transport, accommodation or tickets, and we are not a travel agent.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Accuracy</h2>
        <p>
          AI-generated content can be wrong. Opening hours, prices, distances and weather are
          estimates at the time of planning. Check important details with the venue or provider
          before you travel. We are not liable for losses arising from reliance on a plan.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Your account and fair use</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>You must be 18 or older and provide a working email address.</li>
          <li>Free accounts include [2] new trips per month; paid plans are described at sign-up.</li>
          <li>Do not use the service to generate unlawful, harmful or abusive content, or to
            probe or overload our systems.</li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Changes and termination</h2>
        <p>
          We may change or discontinue features with reasonable notice, and may suspend accounts
          that breach these terms. These terms are governed by the laws of [jurisdiction].
        </p>
      </section>

      <p className="text-sm">
        See also our <Link className="underline" href="/privacy">Privacy Policy</Link>.
      </p>
    </article>
  );
}
