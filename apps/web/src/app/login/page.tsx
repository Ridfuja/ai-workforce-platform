"use client";

import { FormEvent, useState } from "react";
import { useRouter } from "next/navigation";

export default function LoginPage() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const apiUrl = process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault(); setError(""); setBusy(true);
    try {
      const response = await fetch(`${apiUrl}/api/v1/auth/login`, {
        method: "POST", credentials: "include", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ email, password }),
      });
      if (!response.ok) { setError("Unable to sign in with those details."); return; }
      router.push("/dashboard");
    } catch {
      setError("Unable to reach the sign-in service. Try again shortly.");
    } finally {
      setBusy(false);
    }
  }

  return <main className="landing"><p className="eyebrow">Secure access</p><h1>Sign in.</h1><form className="login-form" onSubmit={submit} aria-busy={busy}><label>Email<input type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></label><label>Password<input type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} /></label>{error && <p role="alert" className="error">{error}</p>}<button disabled={busy} type="submit">{busy ? "Signing in…" : "Continue"}</button></form></main>;
}
