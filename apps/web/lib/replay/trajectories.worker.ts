/// <reference lib="webworker" />
/**
 * Web Worker: fetches a run's trajectories and decodes them into typed arrays
 * off the main thread, then transfers the buffers (zero-copy).
 *
 * Message in:  { url: string, dayStart: number, fallbackUrl?: string, headers?: auth header }
 * Message out: { ok: true, data: TripsBinary } | { ok: false, error: string }
 */
import { decodeTrajectories, transferables, type RawTrajectory } from "./decode";

declare const self: DedicatedWorkerGlobalScope;

self.onmessage = async (e: MessageEvent<{ url: string; dayStart: number; fallbackUrl?: string; headers?: Record<string, string> }>) => {
  try {
    let res: Response;
    try {
      res = await fetch(e.data.url, { headers: e.data.headers ?? {} });
    } catch (err) {
      // API unreachable: use the offline demo bundle snapshot if there is one.
      if (!e.data.fallbackUrl) throw err;
      res = await fetch(e.data.fallbackUrl);
    }
    if (!res.ok) throw new Error(`Trajectories request failed (HTTP ${res.status})`);
    const body = (await res.json()) as { vehicles: RawTrajectory[] };
    const data = decodeTrajectories(body.vehicles, e.data.dayStart);
    self.postMessage({ ok: true, data }, transferables(data));
  } catch (err) {
    self.postMessage({ ok: false, error: err instanceof Error ? err.message : String(err) });
  }
};
