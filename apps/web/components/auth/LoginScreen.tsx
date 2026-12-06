"use client";
/** Sign-in form. Errors are announced; the password can be shown; focus starts in the username. */
import { Eye, EyeOff, Loader2, LogIn } from "lucide-react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";
import { useEffect, useState } from "react";
import { Logo } from "@/components/shell/Logo";
import { LoginError, useAuth } from "@/lib/auth/session";

function safeNext(next: string | null): string {
  // Only same-site paths: never redirect to another origin after sign-in.
  return next && next.startsWith("/") && !next.startsWith("//") && next !== "/login" ? next : "/";
}

export function LoginScreen() {
  const { status, login } = useAuth();
  const router = useRouter();
  const next = safeNext(useSearchParams().get("next"));
  const [user, setUser] = useState("");
  const [pw, setPw] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);

  useEffect(() => {
    if (status === "signedIn") router.replace(next);
  }, [status, next, router]);

  const submit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!user.trim() || !pw || busy) return;
    setBusy(true);
    setErr(null);
    try {
      await login(user.trim(), pw);
    } catch (x) {
      setErr(x instanceof LoginError ? x.message : "Sign-in failed. Try again.");
      setPw("");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main id="main" tabIndex={-1} className="relative grid h-dvh place-items-center overflow-y-auto bg-ground px-gutter" data-testid="login">
      <div aria-hidden className="pointer-events-none absolute inset-0 bg-[radial-gradient(60%_50%_at_50%_30%,rgb(45_212_191_/_0.10),transparent_70%)]" />
      <section aria-labelledby="login-h" className="glass-strong relative w-full max-w-sm rounded-[var(--radius-panel)] p-6">
        <div className="mb-5 flex items-center gap-2"><Logo /></div>
        <h1 id="login-h" className="text-lg font-semibold tracking-tight text-ink">Sign in</h1>
        <p className="mt-1 text-micro text-ink-2">KerbIQ: kerb policy lab for Commercial Street, Shivajinagar.</p>

        {status === "disabled" ? (
          <div className="mt-4 space-y-3" data-testid="login-disabled">
            <p className="text-ink-2">Sign-in is not enabled on this server (development mode), so no account is needed.</p>
            <Link href="/" className="inline-flex h-9 items-center rounded-control bg-flow px-3 font-semibold text-[#04201c] hover:brightness-110">Open KerbIQ</Link>
          </div>
        ) : (
          <form className="mt-4 space-y-3" onSubmit={(e) => void submit(e)} noValidate>
            <div>
              <label htmlFor="login-user" className="mb-1 block text-micro text-ink-2">Username</label>
              <input id="login-user" autoFocus autoComplete="username" value={user} onChange={(e) => setUser(e.target.value)} required maxLength={120}
                className="h-10 w-full rounded-control border border-line-strong bg-white/[0.04] px-3 text-ink focus-visible:border-flow focus-visible:outline-2 focus-visible:outline-flow" data-testid="login-user" />
            </div>
            <div>
              <label htmlFor="login-pw" className="mb-1 block text-micro text-ink-2">Password</label>
              <div className="relative">
                <input id="login-pw" type={show ? "text" : "password"} autoComplete="current-password" value={pw} onChange={(e) => setPw(e.target.value)} required maxLength={512}
                  aria-invalid={err ? true : undefined} aria-describedby={err ? "login-err" : undefined}
                  className="h-10 w-full rounded-control border border-line-strong bg-white/[0.04] px-3 pr-10 text-ink focus-visible:border-flow focus-visible:outline-2 focus-visible:outline-flow" data-testid="login-password" />
                <button type="button" onClick={() => setShow((v) => !v)} aria-label={show ? "Hide password" : "Show password"} aria-pressed={show}
                  className="absolute top-1/2 right-1 grid size-8 -translate-y-1/2 place-items-center rounded-control text-ink-2 hover:text-ink">
                  {show ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                </button>
              </div>
            </div>
            {err ? <p id="login-err" role="alert" className="rounded-[10px] border border-block/40 px-2.5 py-2 text-micro text-block-ink" data-testid="login-error">{err}</p> : null}
            {status === "unreachable" ? <p role="status" className="text-micro text-stress">The KerbIQ server isn&apos;t responding right now; sign-in may fail.</p> : null}
            <button type="submit" disabled={busy || !user.trim() || !pw} className="inline-flex h-10 w-full items-center justify-center gap-2 rounded-control bg-flow font-semibold text-[#04201c] hover:brightness-110 disabled:opacity-45" data-testid="login-submit">
              {busy ? <Loader2 className="size-4 animate-spin" aria-hidden /> : <LogIn className="size-4" aria-hidden />} {busy ? "Signing in…" : "Sign in"}
            </button>
            <p className="text-[10.5px] text-ink-2">Access is by invitation. Sessions end after 12 hours or when you close this tab.</p>
          </form>
        )}
      </section>
    </main>
  );
}
