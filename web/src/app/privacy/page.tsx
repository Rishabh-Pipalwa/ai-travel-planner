import type { Metadata } from "next";
import Link from "next/link";

export const metadata: Metadata = { title: "Privacy Policy · Travel Planner" };

const LAST_UPDATED = "19 October 2026";

/**
 * Placeholder privacy policy. Replace the bracketed items and have counsel review before
 * launch; the structure follows what a consumer AI product in India/EU normally needs.
 */
export default function PrivacyPage() {
  return (
    <article className="prose-sm max-w-none space-y-5">
      <header>
        <h1 className="text-2xl font-semibold">Privacy Policy</h1>
        <p className="text-sm text-muted">Last updated {LAST_UPDATED} · Draft, not yet reviewed by counsel</p>
      </header>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Who we are</h2>
        <p>
          Travel Planner is operated by [Company legal name], [registered address]. Questions about
          this policy: <a className="underline" href="mailto:privacy@example.com">privacy@example.com</a>.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">What we collect</h2>
        <ul className="list-disc space-y-1 pl-5">
          <li>Your email address, used to sign you in and to count your plans.</li>
          <li>The trips you describe: destination, dates, budget, interests and chat messages.</li>
          <li>The itineraries we generate for you and the record of each planning run.</li>
          <li>Standard server logs (IP address, browser type, request time) kept for 30 days.</li>
        </ul>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">How we use it</h2>
        <p>
          Your trip details are sent to our AI model provider ([provider name]) to produce the plan,
          and to weather, places and routing services to ground it in real data. We do not sell
          personal data and we do not use your trips to train models.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Retention and deletion</h2>
        <p>
          Trips stay in your account until you delete them. Email [privacy@example.com] to delete
          your account and all associated data; we complete deletion within 30 days.
        </p>
      </section>

      <section className="space-y-2">
        <h2 className="text-lg font-semibold">Your rights</h2>
        <p>
          You can ask for a copy of your data, correct it, or have it erased. Residents of the EU
          and UK have the rights set out in the GDPR; residents of India have the rights set out in
          the Digital Personal Data Protection Act, 2023.
        </p>
      </section>

      <p className="text-sm">
        See also our <Link className="underline" href="/terms">Terms of Service</Link>.
      </p>
    </article>
  );
}
