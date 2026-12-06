/**
 * Sign-in session. The API enforces access (kerbiq/api/auth.py); this store only
 * holds the token and drives the login redirect.
 * - Token kept in sessionStorage: survives reloads, ends when the tab closes.
 * - status: "checking" until /auth/status answers; "disabled" when the server has
 *   no account configured (development); "unreachable" when the API is down (the
 *   offline demo bundle still works); otherwise "signedOut" / "signedIn".
 */
import { create } from "zustand";
import { API_URL } from "@/lib/env";

const KEY = "kerbiq.session";
type Stored = { token: string; username: string; expiresAt: number };
export type AuthStatus = "checking" | "disabled" | "unreachable" | "signedOut" | "signedIn";

function read(): Stored | null {
  if (typeof window === "undefined") return null;
  try {
    const s = JSON.parse(window.sessionStorage.getItem(KEY) ?? "null") as Stored | null;
    return s && s.expiresAt * 1000 > Date.now() ? s : null;
  } catch {
    return null;
  }
}

/** Current bearer token, or null (safe to call outside React). */
export function getToken(): string | null {
  return read()?.token ?? null;
}

/** Authorization header for API calls ({} when signed out or sign-in disabled). */
export function authHeaders(): Record<string, string> {
  const t = getToken();
  return t ? { Authorization: `Bearer ${t}` } : {};
}

type State = {
  status: AuthStatus;
  username: string | null;
  init: () => Promise<void>;
  login: (username: string, password: string) => Promise<void>;
  logout: () => void;
  /** Called by API clients on HTTP 401: the token expired or was revoked. */
  unauthorized: () => void;
};

export class LoginError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export const useAuth = create<State>((set, get) => ({
  status: "checking",
  username: null,
  init: async () => {
    try {
      const r = await fetch(`${API_URL}/auth/status`, { headers: authHeaders() });
      const s = (await r.json()) as { enabled: boolean; username: string | null };
      if (!s.enabled) set({ status: "disabled", username: null });
      else if (s.username) set({ status: "signedIn", username: s.username });
      else {
        window.sessionStorage.removeItem(KEY);
        set({ status: "signedOut", username: null });
      }
    } catch {
      set({ status: "unreachable", username: null });
    }
  },
  login: async (username, password) => {
    let r: Response;
    try {
      r = await fetch(`${API_URL}/auth/login`, {
        method: "POST",
        headers: { "content-type": "application/json" },
        body: JSON.stringify({ username, password }),
      });
    } catch {
      throw new LoginError(0, "Can't reach the KerbIQ server. Check your connection and try again.");
    }
    if (!r.ok) {
      let msg = r.status === 401 ? "Invalid username or password." : `Sign-in failed (HTTP ${r.status}).`;
      try {
        const b = (await r.json()) as { detail?: unknown };
        if (r.status === 429 && typeof b.detail === "string") msg = b.detail;
      } catch {
        /* non-JSON */
      }
      throw new LoginError(r.status, msg);
    }
    const b = (await r.json()) as { token: string; username: string; expires_at: number };
    window.sessionStorage.setItem(KEY, JSON.stringify({ token: b.token, username: b.username, expiresAt: b.expires_at }));
    set({ status: "signedIn", username: b.username });
  },
  logout: () => {
    window.sessionStorage.removeItem(KEY);
    set({ status: "signedOut", username: null });
  },
  unauthorized: () => {
    if (get().status === "disabled") return;
    window.sessionStorage.removeItem(KEY);
    set({ status: "signedOut", username: null });
  },
}));
