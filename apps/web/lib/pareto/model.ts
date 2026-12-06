/**
 * Pareto Explorer model: the dimensions shown, brush filtering (AND across
 * the scatter rectangle and every parallel-axis range) and the equity ramp.
 */
import type { ParetoTrial } from "@/lib/api/types";

export interface Dim {
  key: string;
  label: string;
  unit: string;
  get: (t: ParetoTrial) => number;
  /** Direction that is better, for axis annotation. */
  better: "lower" | "higher";
}

export const DIMS: Dim[] = [
  { key: "delay", label: "Mean delay", unit: "s", get: (t) => t.objectives.mean_delay_s, better: "lower" },
  { key: "co2", label: "CO₂e", unit: "kg", get: (t) => t.objectives.co2_kg, better: "lower" },
  { key: "dp", label: "Double-parking", unit: "veh-min", get: (t) => t.objectives.dp_minutes_total, better: "lower" },
  { key: "benefit", label: "Net city benefit", unit: "₹", get: (t) => t.objectives.net_city_benefit_inr, better: "higher" },
  { key: "gini", label: "Dwell inequality", unit: "Gini", get: (t) => t.objectives.equity_gini_dwell, better: "lower" },
  { key: "cost", label: "Programme cost", unit: "₹", get: (t) => t.total_cost_inr, better: "lower" },
  { key: "compliance", label: "Parked legally", unit: "%", get: (t) => t.compliance_rate * 100, better: "higher" },
];
export const dimBy = (k: string) => DIMS.find((d) => d.key === k)!;

export interface Filters {
  /** Scatter rectangle in data units: delay range x co2 range. */
  rect: { x: [number, number]; y: [number, number] } | null;
  /** Parallel-coordinate ranges by dim key. */
  axes: Record<string, [number, number]>;
}

export const NO_FILTERS: Filters = { rect: null, axes: {} };

export function passes(t: ParetoTrial, f: Filters): boolean {
  if (f.rect) {
    const x = dimBy("delay").get(t);
    const y = dimBy("co2").get(t);
    if (x < f.rect.x[0] || x > f.rect.x[1] || y < f.rect.y[0] || y > f.rect.y[1]) return false;
  }
  for (const [k, [lo, hi]] of Object.entries(f.axes)) {
    const v = dimBy(k).get(t);
    if (v < Math.min(lo, hi) || v > Math.max(lo, hi)) return false;
  }
  return true;
}

export const isFiltered = (f: Filters) => f.rect !== null || Object.keys(f.axes).length > 0;

/** Sequential equity ramp (dataviz-validated, dark surface): low Gini dark → high Gini light. */
export const GINI_RAMP = ["#1757ac", "#2370cd", "#519ced", "#9dc8f7"] as const;

export function giniColor(g: number, lo: number, hi: number): string {
  const k = hi > lo ? (g - lo) / (hi - lo) : 0;
  return GINI_RAMP[Math.min(GINI_RAMP.length - 1, Math.max(0, Math.floor(k * GINI_RAMP.length)))];
}

/** Marker radius (px) with area proportional to revenue; zero revenue gets the minimum. */
export function revenueRadius(rev: number | null | undefined, maxRev: number): number {
  const MIN = 3.5;
  const MAX = 13;
  if (!rev || rev <= 0 || maxRev <= 0) return MIN;
  return MIN + (MAX - MIN) * Math.sqrt(rev / maxRev);
}
