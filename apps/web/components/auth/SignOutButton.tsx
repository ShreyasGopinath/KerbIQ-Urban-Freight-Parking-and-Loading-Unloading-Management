"use client";
import { LogOut } from "lucide-react";
import { useRouter } from "next/navigation";
import { useAuth } from "@/lib/auth/session";

/** Shown only when signed in to a server with sign-in enabled. */
export function SignOutButton() {
  const { status, username, logout } = useAuth();
  const router = useRouter();
  if (status !== "signedIn") return null;
  return (
    <button type="button" onClick={() => { logout(); router.replace("/login"); }} title={`Signed in as ${username}`} aria-label={`Sign out (${username})`}
      className="inline-flex h-8 shrink-0 items-center gap-1.5 rounded-control px-2 text-ink-2 hover:text-ink" data-testid="sign-out">
      <LogOut className="size-4" aria-hidden /> <span className="hidden lg:inline">Sign out</span>
    </button>
  );
}
