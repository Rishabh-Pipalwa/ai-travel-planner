import { Suspense } from "react";
import { TripView } from "@/components/TripView";

async function Resolved({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  return <TripView id={id} />;
}

export default function TripPage({ params }: { params: Promise<{ id: string }> }) {
  return (
    <Suspense fallback={<p className="text-sm text-muted">Loading…</p>}>
      <Resolved params={params} />
    </Suspense>
  );
}
