"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Logo } from "@/components/brand";
import { Button, Card, CardBody, ErrorBanner, Input, Label } from "@/components/ui/primitives";
import { authConfigured, getSupabase } from "@/lib/supabase";

export function AuthForm({ mode }: { mode: "login" | "register" }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    if (password.length < 8) return setError("Password must be at least 8 characters.");
    const sb = getSupabase();
    if (!sb) return;
    setBusy(true);
    try {
      if (mode === "login") {
        const { error: err } = await sb.auth.signInWithPassword({ email, password });
        if (err) throw err;
        router.push("/dashboard");
      } else {
        const { data, error: err } = await sb.auth.signUp({ email, password });
        if (err) throw err;
        if (data.session) router.push("/dashboard");
        else setNotice("Account created. Check your email to confirm your address, then sign in.");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  const title = mode === "login" ? "Sign in to ClaimKit AI" : "Create your account";
  return (
    <main className="flex min-h-screen items-center justify-center bg-slate-50 px-5 py-10">
      <div className="w-full max-w-md">
        <div className="mb-6 flex justify-center"><Logo /></div>
        <Card>
          <CardBody className="space-y-4 py-6">
            <h1 className="text-xl font-semibold text-navy-900">{title}</h1>
            {!authConfigured ? (
              <div className="space-y-3">
                <div className="rounded-lg border border-amber-300 bg-amber-50 px-4 py-3 text-sm text-amber-900">
                  <b>Demo mode.</b> Sign-in is not configured (no Supabase keys in <code>.env.local</code>), so the app runs with a single local demo user. Do not store real documents in demo mode.
                </div>
                <Button className="w-full" onClick={() => router.push("/dashboard")}>Continue in demo mode</Button>
              </div>
            ) : (
              <form onSubmit={submit} className="space-y-4">
                <div><Label htmlFor="email">Email</Label><Input id="email" type="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} /></div>
                <div><Label htmlFor="password">Password</Label><Input id="password" type="password" autoComplete={mode === "login" ? "current-password" : "new-password"} required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} /></div>
                {error && <ErrorBanner message={error} />}
                {notice && <div className="rounded-lg bg-verified-soft px-4 py-3 text-sm text-verified">{notice}</div>}
                <Button type="submit" className="w-full" loading={busy}>{mode === "login" ? "Sign in" : "Create account"}</Button>
              </form>
            )}
            <p className="text-center text-sm text-slate-500">
              {mode === "login" ? <>New here? <Link className="font-medium text-navy-900 underline" href="/register">Create an account</Link></> : <>Already registered? <Link className="font-medium text-navy-900 underline" href="/login">Sign in</Link></>}
            </p>
          </CardBody>
        </Card>
      </div>
    </main>
  );
}
