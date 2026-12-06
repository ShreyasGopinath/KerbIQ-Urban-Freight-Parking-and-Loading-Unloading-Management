/**
 * Ambient background traffic.
 *
 * What is modelled: the expected number of background vehicles on each link,
 * from Little's law: N = flow (veh/h) / speed (km/h) * length (km), using the
 * run's recorded modelled flow and speed ratio for the 5-minute bin. What is
 * NOT modelled: where those vehicles are. Dots are placed at deterministic
 * pseudo-random phases and move at the modelled link speed, so positions are
 * illustrative while counts and speeds come from the run.
 */
import type { RoadDatum, SpeedMatrix } from "@/lib/map/derive";
import type { LngLat } from "@/lib/map/derive";

export interface RoadGeometry {
  /** Cumulative length (m) at each vertex, per road. */
  cum: Float64Array[];
  lengthM: Float64Array;
}

const M_PER_DEG = 111_320;

export function roadGeometry(roads: RoadDatum[]): RoadGeometry {
  const cum: Float64Array[] = [];
  const lengthM = new Float64Array(roads.length);
  roads.forEach((r, i) => {
    const c = new Float64Array(r.path.length);
    for (let k = 1; k < r.path.length; k++) {
      const [x0, y0] = r.path[k - 1];
      const [x1, y1] = r.path[k];
      const mx = M_PER_DEG * Math.cos((y0 * Math.PI) / 180);
      c[k] = c[k - 1] + Math.hypot((x1 - x0) * mx, (y1 - y0) * M_PER_DEG);
    }
    cum.push(c);
    lengthM[i] = c[c.length - 1] || 0;
  });
  return { cum, lengthM };
}

/** Deterministic hash in [0, 1) so particle phases never depend on Math.random. */
function hash01(a: number, b: number): number {
  let h = (a * 374761393 + b * 668265263) | 0;
  h = Math.imul(h ^ (h >>> 13), 1274126177);
  return ((h ^ (h >>> 16)) >>> 0) / 4294967296;
}

export interface Particle {
  road: number;
  phase: number;
}

/** Expected background vehicles on a road for a bin (Little's law). */
export function expectedVehicles(flowVehH: number, speedKmh: number, lengthM: number): number {
  if (!(flowVehH > 0) || !(speedKmh > 0)) return 0;
  return (flowVehH / speedKmh) * (lengthM / 1000);
}

/**
 * Particles for one bin. `scale` < 1 thins them (low-power mode); the count
 * per road is floor(N*scale) plus one more with probability frac (hashed, so
 * stable across frames within a bin).
 */
export function particlesForBin(
  roads: RoadDatum[],
  geo: RoadGeometry,
  speeds: SpeedMatrix,
  flows: Float32Array,
  bin: number,
  scale: number,
): Particle[] {
  const out: Particle[] = [];
  const nb = speeds.nBins;
  for (let r = 0; r < roads.length; r++) {
    const flow = flows[r * nb + bin];
    const ratio = speeds.ratios[r * nb + bin];
    const v = roads[r].freeFlowKmh * (Number.isNaN(ratio) ? 1 : ratio);
    const n = expectedVehicles(flow, v, geo.lengthM[r]) * scale;
    const whole = Math.floor(n);
    const extra = hash01(r, 7919) < n - whole ? 1 : 0;
    for (let k = 0; k < whole + extra; k++) out.push({ road: r, phase: hash01(r, k + 1) });
  }
  return out;
}

/** Position of a particle at simulated time t (s): moves at the modelled link speed. */
export function particlePosition(
  p: Particle,
  t: number,
  roads: RoadDatum[],
  geo: RoadGeometry,
  speedKmh: number,
): LngLat {
  const path = roads[p.road].path;
  const L = geo.lengthM[p.road];
  if (L <= 0 || path.length < 2) return path[0];
  const s = (((p.phase * L + (t * speedKmh) / 3.6) % L) + L) % L;
  const c = geo.cum[p.road];
  let k = 1;
  while (k < c.length - 1 && c[k] < s) k++;
  const f = (s - c[k - 1]) / Math.max(c[k] - c[k - 1], 1e-9);
  const [x0, y0] = path[k - 1];
  const [x1, y1] = path[k];
  return [x0 + (x1 - x0) * f, y0 + (y1 - y0) * f];
}
