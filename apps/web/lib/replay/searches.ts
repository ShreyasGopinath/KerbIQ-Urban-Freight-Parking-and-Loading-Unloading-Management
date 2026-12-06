/**
 * Searching (cruising) intervals: from a vehicle's arrival at its destination
 * (last trajectory point) to the start of its first stop. The engine models
 * search as a delay at the destination, not a route, so this is drawn as a
 * halo at the arrival point. Intervals shorter than 1 s are ignored.
 */
import type { StopIndex } from "@/lib/map/derive";
import type { TripsBinary } from "./decode";

export interface SearchIntervals {
  start: Float64Array;
  end: Float64Array;
  position: [number, number][];
}

export function searchIntervals(trips: TripsBinary, stops: StopIndex): SearchIntervals {
  const firstStop = new Map<number, number>();
  for (let i = 0; i < stops.n; i++) {
    const v = stops.vehicleId[i];
    const prev = firstStop.get(v);
    if (prev === undefined || stops.start[i] < prev) firstStop.set(v, stops.start[i]);
  }
  const s: number[] = [];
  const e: number[] = [];
  const pos: [number, number][] = [];
  for (let p = 0; p < trips.length; p++) {
    const arrive = trips.tEnd[p] + trips.dayStart;
    const park = firstStop.get(trips.vehicleId[p]);
    if (park === undefined || park - arrive < 1) continue;
    const last = (p + 1 < trips.length ? trips.startIndices[p + 1] : trips.timestamps.length) - 1;
    s.push(arrive);
    e.push(park);
    pos.push([trips.positions[2 * last], trips.positions[2 * last + 1]]);
  }
  return { start: Float64Array.from(s), end: Float64Array.from(e), position: pos };
}
