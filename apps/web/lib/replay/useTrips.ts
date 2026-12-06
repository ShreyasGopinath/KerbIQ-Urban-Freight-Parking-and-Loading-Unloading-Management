"use client";
/**
 * Loads a run's trajectories through the decoding Web Worker. One worker per
 * request; results are cached per run so switching back is instant.
 */
import { useEffect, useState } from "react";
import { bundleKey } from "@/lib/api/client";
import { authHeaders } from "@/lib/auth/session";
import { API_URL } from "@/lib/env";
import type { TripsBinary } from "./decode";

const cache = new Map<string, TripsBinary>();

export interface TripsState {
  trips: TripsBinary | null;
  error: string | null;
  loading: boolean;
}

export function useTrips(runId: string | null, dayStart: number | null): TripsState {
  const key = runId && dayStart !== null ? `${runId}@${dayStart}` : null;
  // Result of the last worker round-trip, tagged with the key it belongs to.
  const [result, setResult] = useState<{ key: string; trips: TripsBinary | null; error: string | null } | null>(null);

  useEffect(() => {
    if (!key || !runId || dayStart === null || cache.has(key)) return;
    const worker = new Worker(new URL("./trajectories.worker.ts", import.meta.url), { type: "module" });
    worker.onmessage = (e: MessageEvent<{ ok: true; data: TripsBinary } | { ok: false; error: string }>) => {
      if (e.data.ok) {
        cache.set(key, e.data.data);
        setResult({ key, trips: e.data.data, error: null });
      } else {
        setResult({ key, trips: null, error: e.data.error });
      }
      worker.terminate();
    };
    worker.onerror = (e) => {
      setResult({ key, trips: null, error: e.message || "Trajectory worker failed" });
      worker.terminate();
    };
    const path = `/runs/${encodeURIComponent(runId)}/trajectories`;
    worker.postMessage({
      url: `${API_URL}${path}`,
      fallbackUrl: `${window.location.origin}/demo-bundle/${bundleKey(path)}.json`,
      headers: authHeaders(),
      dayStart,
    });
    return () => worker.terminate();
  }, [key, runId, dayStart]);

  if (!key) return { trips: null, error: null, loading: false };
  const hit = cache.get(key);
  if (hit) return { trips: hit, error: null, loading: false };
  if (result?.key === key) return { trips: result.trips, error: result.error, loading: false };
  return { trips: null, error: null, loading: true };
}
