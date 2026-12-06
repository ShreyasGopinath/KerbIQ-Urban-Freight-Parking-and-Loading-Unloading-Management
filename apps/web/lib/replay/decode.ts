/**
 * Trajectory decoding into flat typed arrays for deck.gl binary attributes.
 *
 * Pure functions (no DOM, no worker APIs) so they run in the Web Worker and
 * in unit tests alike. Each vehicle becomes one path whose vertices are the
 * engine's recorded points (edge entries + arrival). Times are stored as
 * seconds since `dayStart` in Float32 (16 h fits with 1/16 s precision).
 */

/** Engine VehicleState codes (services/sim/kerbiq/engine/vehicle.py). */
export const VSTATE = { EN_ROUTE: 1, SEARCHING: 2 } as const;

/** Trail colour/width group. Non-motorised classes share one neutral slot. */
export const CLASS_GROUPS = ["lcv", "goods3w", "mcv", "nonmotor"] as const;
export type ClassGroup = (typeof CLASS_GROUPS)[number];

export function classGroup(cls: string): ClassGroup {
  if (cls === "lcv" || cls === "goods3w" || cls === "mcv") return cls;
  return "nonmotor"; // cargobike, handcart
}

export interface RawTrajectory {
  vehicle_id: number;
  vehicle_class: string;
  t_s: number[];
  lon: number[];
  lat: number[];
  state: number[];
}

export interface TripsBinary {
  /** Number of paths (vehicles with >= 2 points). */
  length: number;
  /** Vertex offset of each path; length = `length`. */
  startIndices: Uint32Array;
  /** lon,lat per vertex (Float64: Float32 loses ~1 m at 77.6° E). */
  positions: Float64Array;
  /** Seconds since dayStart per vertex. */
  timestamps: Float32Array;
  /** Class group index (into CLASS_GROUPS) per vertex. */
  group: Uint8Array;
  /** Per path: vehicle id, first and last time (s since dayStart). */
  vehicleId: Int32Array;
  tStart: Float32Array;
  tEnd: Float32Array;
  /** Seconds since midnight that timestamps are relative to. */
  dayStart: number;
}

/** Decode API trajectories into flat arrays. Paths with < 2 points are skipped. */
export function decodeTrajectories(vehicles: RawTrajectory[], dayStart: number): TripsBinary {
  const kept = vehicles.filter((v) => v.t_s.length >= 2 && v.lon.length === v.t_s.length);
  let nVert = 0;
  for (const v of kept) nVert += v.t_s.length;

  const startIndices = new Uint32Array(kept.length);
  const positions = new Float64Array(nVert * 2);
  const timestamps = new Float32Array(nVert);
  const group = new Uint8Array(nVert);
  const vehicleId = new Int32Array(kept.length);
  const tStart = new Float32Array(kept.length);
  const tEnd = new Float32Array(kept.length);

  let o = 0;
  kept.forEach((v, p) => {
    startIndices[p] = o;
    vehicleId[p] = v.vehicle_id;
    const g = CLASS_GROUPS.indexOf(classGroup(v.vehicle_class));
    for (let i = 0; i < v.t_s.length; i++, o++) {
      positions[2 * o] = v.lon[i];
      positions[2 * o + 1] = v.lat[i];
      timestamps[o] = v.t_s[i] - dayStart;
      group[o] = g;
    }
    tStart[p] = v.t_s[0] - dayStart;
    tEnd[p] = v.t_s[v.t_s.length - 1] - dayStart;
  });

  return { length: kept.length, startIndices, positions, timestamps, group, vehicleId, tStart, tEnd, dayStart };
}

/** Number of paths whose span covers time t (s since dayStart): vehicles moving at t. */
export function activeTrips(b: TripsBinary, t: number): number {
  let n = 0;
  for (let p = 0; p < b.length; p++) if (b.tStart[p] <= t && b.tEnd[p] > t) n++;
  return n;
}

/** Buffers to transfer (zero-copy) from the worker. */
export function transferables(b: TripsBinary): ArrayBuffer[] {
  return [b.startIndices, b.positions, b.timestamps, b.group, b.vehicleId, b.tStart, b.tEnd].map(
    (a) => a.buffer as ArrayBuffer,
  );
}
