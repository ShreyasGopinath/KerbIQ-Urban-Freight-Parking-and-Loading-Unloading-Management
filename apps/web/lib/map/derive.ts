/**
 * Pure transforms from API payloads to compact, render-ready arrays.
 * Computed once per payload (memoised by callers); per-frame work only reads
 * the typed arrays these produce.
 */
import type {
  BayFeature,
  BayOccupancyIntervals,
  EdgeSpeedsResponse,
  NetworkResponse,
  KerbResponse,
  PoisResponse,
  StopsResponse,
} from "@/lib/api/types";
import { BAY_END_GAP_M, BAY_STRIP_WIDTH_M } from "./visual";

export type LngLat = [number, number];

export interface RoadDatum {
  index: number;
  key: string;
  path: LngLat[];
  highway: string;
  freeFlowKmh: number;
  lengthM: number;
}

export const edgeKey = (u: number, v: number, k: number) => `${u}-${v}-${k}`;

export function deriveRoads(net: NetworkResponse): RoadDatum[] {
  return net.features.map((f, index) => ({
    index,
    key: edgeKey(f.properties.u, f.properties.v, f.properties.key),
    path: f.geometry.coordinates as LngLat[],
    highway: Array.isArray(f.properties.highway) ? f.properties.highway.join(" / ") : f.properties.highway,
    freeFlowKmh: f.properties.speed_kmh,
    lengthM: f.properties.length,
  }));
}

/** Speed ratios aligned to road order: ratios[roadIndex * nBins + bin] (NaN = no data). */
export interface SpeedMatrix {
  nBins: number;
  binS: number;
  start: number;
  ratios: Float32Array;
  /** Modelled flow veh/h, same layout as ratios; null for runs recorded before flow output. */
  flows: Float32Array | null;
}

export function deriveSpeedMatrix(roads: RoadDatum[], sp: EdgeSpeedsResponse): SpeedMatrix {
  const nBins = sp.bin_start_s.length;
  const ratios = new Float32Array(roads.length * nBins).fill(Number.NaN);
  const hasFlow = sp.edges.some((e) => Array.isArray(e.flow));
  const flows = hasFlow ? new Float32Array(roads.length * nBins).fill(Number.NaN) : null;
  const byKey = new Map(roads.map((r) => [r.key, r.index]));
  for (const e of sp.edges) {
    const i = byKey.get(edgeKey(e.u, e.v, e.key));
    if (i === undefined) continue;
    for (let b = 0; b < nBins; b++) {
      const r = e.ratio[b];
      ratios[i * nBins + b] = r === null || r === undefined ? Number.NaN : r;
      const f = e.flow?.[b];
      if (flows) flows[i * nBins + b] = f === null || f === undefined ? Number.NaN : f;
    }
  }
  return { nBins, binS: sp.bin_s, start: sp.bin_start_s[0] ?? 0, ratios, flows };
}

export interface BayDatum {
  index: number;
  id: string;
  legal: boolean;
  polygon: LngLat[];
  lengthM: number;
  /** Max simultaneous vehicles of any one class (cap_* columns). */
  maxCap: number;
  caps: Record<string, number>;
}

const M_PER_DEG_LAT = 111_320;

/** Thin rectangle around a kerb line, trimmed at both ends to show bay gaps. */
function stripPolygon(coords: LngLat[]): LngLat[] | null {
  if (coords.length < 2) return null;
  const a = coords[0];
  const b = coords[coords.length - 1];
  const mLon = M_PER_DEG_LAT * Math.cos((a[1] * Math.PI) / 180);
  const dx = (b[0] - a[0]) * mLon;
  const dy = (b[1] - a[1]) * M_PER_DEG_LAT;
  const len = Math.hypot(dx, dy);
  if (len < 2 * BAY_END_GAP_M + 0.2) return null;
  const ux = dx / len;
  const uy = dy / len;
  const g = BAY_END_GAP_M;
  const w = BAY_STRIP_WIDTH_M / 2;
  const at = (s: number, n: number): LngLat => [
    a[0] + (ux * s - uy * n) / mLon,
    a[1] + (uy * s + ux * n) / M_PER_DEG_LAT,
  ];
  return [at(g, -w), at(len - g, -w), at(len - g, w), at(g, w), at(g, -w)];
}

function bayLine(f: BayFeature): LngLat[] {
  const g = f.geometry;
  return (g.type === "LineString" ? g.coordinates : g.coordinates.flat()) as LngLat[];
}

export function deriveBays(kerb: KerbResponse): BayDatum[] {
  const out: BayDatum[] = [];
  for (const f of kerb.features) {
    const polygon = stripPolygon(bayLine(f));
    if (!polygon) continue;
    const p = f.properties;
    const caps = {
      handcart: p.cap_handcart ?? 0,
      cargobike: p.cap_cargobike ?? 0,
      goods3w: p.cap_goods3w ?? 0,
      lcv: p.cap_lcv ?? 0,
      mcv: p.cap_mcv ?? 0,
    };
    out.push({
      index: out.length,
      id: p.bay_id,
      legal: p.legal_flag === 1,
      polygon,
      lengthM: p.length_m,
      maxCap: Math.max(1, ...Object.values(caps)),
      caps,
    });
  }
  return out;
}

/** Intervals re-indexed to bay order and sorted by start time. */
export interface OccupancyIndex {
  bayIndex: Int32Array;
  start: Float64Array;
  end: Float64Array;
  /** Number of bays referenced by the run but missing from the inventory. */
  unmatched: number;
}

export function deriveOccupancy(bays: BayDatum[], occ: BayOccupancyIntervals): OccupancyIndex {
  const byId = new Map(bays.map((b) => [b.id, b.index]));
  const rows: [number, number, number][] = [];
  let unmatched = 0;
  occ.bay_id.forEach((id, i) => {
    const bi = byId.get(id);
    if (bi === undefined) unmatched++;
    else rows.push([bi, occ.t_start[i], occ.t_end[i]]);
  });
  rows.sort((x, y) => x[1] - y[1]);
  return {
    bayIndex: Int32Array.from(rows, (r) => r[0]),
    start: Float64Array.from(rows, (r) => r[1]),
    end: Float64Array.from(rows, (r) => r[2]),
    unmatched,
  };
}

/**
 * Vehicles in each bay at time t. Writes into `out` (length = bays) and
 * returns a cheap signature so callers only re-render when occupancy changed.
 */
export function occupancyAt(idx: OccupancyIndex, t: number, out: Uint8Array): number {
  out.fill(0);
  let sig = 0;
  for (let i = 0; i < idx.start.length; i++) {
    if (idx.start[i] > t) break; // sorted by start
    if (idx.end[i] > t) {
      out[idx.bayIndex[i]]++;
      sig = (sig * 31 + idx.bayIndex[i] + 1) | 0;
    }
  }
  return sig;
}

export interface PoiDatum {
  id: string;
  name: string;
  category: string;
  ratePerDay: number;
  position: LngLat;
}

export function derivePois(p: PoisResponse): PoiDatum[] {
  return p.features.map((f) => ({
    id: f.properties.poi_id,
    name: f.properties.name,
    category: f.properties.category,
    ratePerDay: f.properties.delivery_rate_per_day,
    position: f.geometry.coordinates as LngLat,
  }));
}

/** Observed min/max speed ratio over the whole run (for the legend). */
export function speedRange(m: SpeedMatrix): [number, number] | null {
  let lo = Infinity;
  let hi = -Infinity;
  for (const r of m.ratios) {
    if (Number.isNaN(r)) continue;
    if (r < lo) lo = r;
    if (r > hi) hi = r;
  }
  return Number.isFinite(lo) ? [lo, hi] : null;
}

const EARTH_R_M = 6_371_008.8;

/** Study-area circle (the extraction radius used to build the network). */
export function studyCircle(lon: number, lat: number, radiusM: number, n = 128): LngLat[] {
  const out: LngLat[] = [];
  const dLat = (radiusM / EARTH_R_M) * (180 / Math.PI);
  const dLon = dLat / Math.cos((lat * Math.PI) / 180);
  for (let i = 0; i <= n; i++) {
    const a = (i / n) * 2 * Math.PI;
    out.push([lon + dLon * Math.cos(a), lat + dLat * Math.sin(a)]);
  }
  return out;
}

export const STOP_MODES = ["legal", "footpath", "double"] as const;
export type StopModeName = (typeof STOP_MODES)[number];

/** Kerbside stops sorted by start time, as typed arrays. */
export interface StopIndex {
  n: number;
  mode: Uint8Array; // index into STOP_MODES
  start: Float64Array;
  end: Float64Array;
  position: LngLat[];
  vehicleId: Int32Array;
  vehicleClass: string[];
}

export function deriveStops(s: StopsResponse): StopIndex {
  const order = s.t_start.map((_, i) => i).sort((a, b) => s.t_start[a] - s.t_start[b] || s.vehicle_id[a] - s.vehicle_id[b]);
  return {
    n: order.length,
    mode: Uint8Array.from(order, (i) => STOP_MODES.indexOf(s.mode[i])),
    start: Float64Array.from(order, (i) => s.t_start[i]),
    end: Float64Array.from(order, (i) => s.t_end[i]),
    position: order.map((i) => [s.lon[i], s.lat[i]] as LngLat),
    vehicleId: Int32Array.from(order, (i) => s.vehicle_id[i]),
    vehicleClass: order.map((i) => s.vehicle_class[i]),
  };
}

/** Indices of stops active at t (start <= t < end). */
export function activeStops(idx: StopIndex, t: number): number[] {
  const out: number[] = [];
  for (let i = 0; i < idx.n; i++) {
    if (idx.start[i] > t) break;
    if (idx.end[i] > t) out.push(i);
  }
  return out;
}
