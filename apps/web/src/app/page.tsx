import Link from "next/link";

export default function HomePage() {
  return (
    <main className="landing">
      <p className="eyebrow">AI Workforce Platform</p>
      <h1>Manage work through a digital workforce.</h1>
      <p className="lede">Create an organisation, choose a workspace, and prepare your first project.</p>
      <div className="actions"><Link className="button" href="/login">Sign in</Link><Link className="button secondary" href="/dashboard">Open dashboard</Link></div>
    </main>
  );
}
