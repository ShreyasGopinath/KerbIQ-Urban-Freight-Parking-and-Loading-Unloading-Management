"use client";
/** Live run progress from the API WebSocket (status + seeds completed). */
import { useEffect, useState } from "react";
import { getToken } from "@/lib/auth/session";
import { API_URL } from "@/lib/env";

export interface Progress {
  status: "queued" | "running" | "completed" | "failed";
  done: number;
  total: number;
  error: string | null;
}

export function useRunProgress(runId: string | null, total: number): Progress | null {
  const [p, setP] = useState<{ id: string; v: Progress } | null>(null);
  useEffect(() => {
    if (!runId) return;
    const token = getToken();
    const q = token ? `?token=${encodeURIComponent(token)}` : "";
    const ws = new WebSocket(`${API_URL.replace(/^http/, "ws")}/ws/runs/${encodeURIComponent(runId)}${q}`);
    ws.onmessage = (e) => {
      const m = JSON.parse(String(e.data)) as { status?: Progress["status"]; n_seeds_done?: number; n_seeds?: number; error?: string | null };
      if (!m.status) {
        setP({ id: runId, v: { status: "failed", done: 0, total, error: m.error ?? "Run not found" } });
        return;
      }
      setP({ id: runId, v: { status: m.status, done: m.n_seeds_done ?? 0, total: m.n_seeds ?? total, error: m.error ?? null } });
    };
    ws.onerror = () => setP({ id: runId, v: { status: "failed", done: 0, total, error: "Lost connection to the simulation API" } });
    return () => ws.close();
  }, [runId, total]);
  if (!runId) return null;
  return p?.id === runId ? p.v : { status: "queued", done: 0, total, error: null };
}
