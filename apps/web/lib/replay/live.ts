"use client";
/**
 * Coarse, render-safe views of the transient playhead. React components
 * re-render only when the 5-minute bin or the set of occupied bays changes,
 * not on every animation frame.
 */
import { useCallback, useSyncExternalStore } from "react";
import { activeStops, occupancyAt, type OccupancyIndex, type StopIndex } from "@/lib/map/derive";
import { playhead, type PlayheadState } from "@/lib/store/playhead";
import { binIndex } from "@/lib/time";

export function usePlayhead<T extends string | number | boolean>(sel: (s: PlayheadState) => T): T {
  const get = useCallback(() => sel(playhead.getState()), [sel]);
  return useSyncExternalStore(playhead.subscribe, get, get);
}

/** Current timeseries bin index (0 when there is no run). */
export function useBin(start: number, binS: number, n: number): number {
  const sel = useCallback(
    (s: PlayheadState) => (n > 0 ? binIndex(s.t, start, binS, n) : 0),
    [start, binS, n],
  );
  return usePlayhead(sel);
}

/**
 * Shared occupancy buffer for one OccupancyIndex. Recomputed lazily when time
 * changes; `sig` changes only when some bay's count changes.
 */
export class OccupancyTracker {
  readonly counts: Uint8Array;
  sig = 0;
  occupied = 0;
  vehicles = 0;
  private lastT = Number.NaN;
  constructor(
    readonly index: OccupancyIndex,
    nBays: number,
  ) {
    this.counts = new Uint8Array(nBays);
  }
  update(t: number): number {
    if (t === this.lastT) return this.sig;
    this.lastT = t;
    this.sig = occupancyAt(this.index, t, this.counts);
    let occ = 0;
    let veh = 0;
    for (let i = 0; i < this.counts.length; i++) {
      if (this.counts[i] > 0) occ++;
      veh += this.counts[i];
    }
    this.occupied = occ;
    this.vehicles = veh;
    return this.sig;
  }
}

const trackers = new WeakMap<OccupancyIndex, OccupancyTracker>();
export function trackerFor(index: OccupancyIndex, nBays: number): OccupancyTracker {
  let t = trackers.get(index);
  if (!t) {
    t = new OccupancyTracker(index, nBays);
    trackers.set(index, t);
  }
  return t;
}

/** Subscribe to occupancy changes; returns the tracker (or null) and its signature. */
export function useOccupancy(index: OccupancyIndex | null, nBays: number) {
  const tracker = index ? trackerFor(index, nBays) : null;
  const get = useCallback(() => (tracker ? tracker.update(playhead.getState().t) : 0), [tracker]);
  const sig = useSyncExternalStore(playhead.subscribe, get, get);
  return { tracker, sig };
}

/** Stops active at the playhead; React re-renders only when the set changes. */
export interface ActiveStops {
  ids: number[];
  counts: [number, number, number]; // legal, footpath, double
  sig: string;
}

const EMPTY_ACTIVE: ActiveStops = { ids: [], counts: [0, 0, 0], sig: "" };
const activeCache = new WeakMap<StopIndex, ActiveStops>();

export function useActiveStops(index: StopIndex | null): ActiveStops {
  const get = useCallback(() => {
    if (!index) return EMPTY_ACTIVE;
    const ids = activeStops(index, playhead.getState().t);
    const sig = ids.join(",");
    const prev = activeCache.get(index);
    if (prev && prev.sig === sig) return prev; // stable reference => no re-render
    const counts: [number, number, number] = [0, 0, 0];
    for (const i of ids) counts[index.mode[i]]++;
    const next = { ids, counts, sig };
    activeCache.set(index, next);
    return next;
  }, [index]);
  return useSyncExternalStore(playhead.subscribe, get, get);
}
