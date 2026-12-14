export default function DashboardLoading() {
  return (
    <main className="dashboard" aria-busy="true" aria-live="polite">
      <p className="eyebrow">Organisation dashboard</p>
      <h1>Loading your workspace…</h1>
      <p className="lede">Fetching projects, tasks, and build activity.</p>
      <div className="loading-grid" aria-hidden="true">
        <div className="loading-card" />
        <div className="loading-card" />
        <div className="loading-card" />
      </div>
    </main>
  );
}
