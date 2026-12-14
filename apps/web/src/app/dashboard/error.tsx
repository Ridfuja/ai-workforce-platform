"use client";

export default function DashboardError({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <main className="dashboard" role="alert">
      <p className="eyebrow">Organisation dashboard</p>
      <h1>We couldn’t load this workspace.</h1>
      <p className="lede">The service may be starting or temporarily unavailable. Try again without losing your local session.</p>
      <button type="button" onClick={() => reset()}>Try again</button>
    </main>
  );
}
