"use client";
/**
 * Sends signed-out visitors to /login (returning them afterwards) and hides the
 * app (hidden, inert) until the session is known, so nothing flashes before the redirect. The
 * API enforces access on its own; this is the user-facing half.
 */
import { useQueryClient } from "@tanstack/react-query";
import { Loader2 } from "lucide-react";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, type ReactNode } from "react";
import { useAuth } from "@/lib/auth/session";

export function AuthGate({ children }: { children: ReactNode }) {
  const status = useAuth((s) => s.status);
  const init = useAuth((s) => s.init);
  const pathname = usePathname();
  const router = useRouter();
  const qc = useQueryClient();
  const prev = useRef(status);
  const onLogin = pathname === "/login";

  useEffect(() => {
    void init();
  }, [init]);

  // Signed in (or out): drop cached 401 errors so every screen refetches with the new token.
  useEffect(() => {
    if (prev.current !== status && (status === "signedIn" || status === "signedOut")) qc.resetQueries();
    prev.current = status;
  }, [status, qc]);

  useEffect(() => {
    if (status === "signedOut" && !onLogin) {
      const next = window.location.pathname + window.location.search;
      router.replace(`/login?next=${encodeURIComponent(next)}`);
    }
  }, [status, onLogin, router]);

  // Keep the page mounted (hidden and inert) instead of dropping it: Next.js validates every
  // route segment, and nothing is visible or focusable until the session is confirmed.
  const blocked = !onLogin && (status === "checking" || status === "signedOut");
  return (
    <>
      {blocked ? (
        <div className="fixed inset-0 z-[90] grid place-items-center bg-ground text-ink-2" role="status" data-testid="auth-checking">
          <p className="flex items-center gap-2"><Loader2 className="size-4 animate-spin" aria-hidden /> {status === "checking" ? "Checking your session…" : "Redirecting to sign in…"}</p>
        </div>
      ) : null}
      <div className={blocked ? "hidden" : "contents"} inert={blocked} aria-hidden={blocked || undefined}>
        {children}
      </div>
    </>
  );
}
