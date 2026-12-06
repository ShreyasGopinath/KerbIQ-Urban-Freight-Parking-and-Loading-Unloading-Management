/**
 * Cost of inaction: what keeping run A (status quo) instead of adopting run B
 * has cost by simulated time t, in INR.
 *
 *   delay  = (VHL_A - VHL_B) x value of time            [veh-h x INR/h]
 *   fuel   = (CO2_A - CO2_B) / kg CO2 per litre x INR/L  [extra fuel burnt]
 *   fines  =  Fines_B - Fines_A                          [enforcement revenue forgone]
 *   total  = delay + fuel + fines
 *
 * Each quantity is the cumulative per-5-minute series from the runs'
 * timeseries (veh_hours_lost, co2_kg, fines_inr), with the current bin
 * prorated linearly. Negative values mean the status quo is cheaper so far.
 */
export interface EconBin {
  bin_start_s: number;
  veh_hours_lost?: number | null;
  co2_kg?: number | null;
  fines_inr?: number | null;
}

export interface Economics {
  driver_vot_inr_per_hr: number;
  fuel_price_inr_per_l: number;
  co2_kg_per_litre_fuel: number;
}

export interface CostParts {
  delay: number;
  fuel: number;
  fines: number;
  total: number;
}

/** Prefix sums so lookups at any t are O(1). Null bins (older runs) count as 0. */
export function cumulative(bins: EconBin[]) {
  const n = bins.length;
  const vhl = new Float64Array(n + 1);
  const co2 = new Float64Array(n + 1);
  const fines = new Float64Array(n + 1);
  bins.forEach((b, i) => {
    vhl[i + 1] = vhl[i] + (b.veh_hours_lost ?? 0);
    co2[i + 1] = co2[i] + (b.co2_kg ?? 0);
    fines[i + 1] = fines[i] + (b.fines_inr ?? 0);
  });
  return { vhl, co2, fines, n };
}

export type Cumulative = ReturnType<typeof cumulative>;

function at(c: Float64Array, n: number, t: number, start: number, binS: number): number {
  const x = (t - start) / binS;
  if (x <= 0) return 0;
  if (x >= n) return c[n];
  const i = Math.floor(x);
  return c[i] + (c[i + 1] - c[i]) * (x - i);
}

export function costOfInaction(a: Cumulative, b: Cumulative, e: Economics, t: number, start: number, binS: number): CostParts {
  const dv = at(a.vhl, a.n, t, start, binS) - at(b.vhl, b.n, t, start, binS);
  const dc = at(a.co2, a.n, t, start, binS) - at(b.co2, b.n, t, start, binS);
  const df = at(b.fines, b.n, t, start, binS) - at(a.fines, a.n, t, start, binS);
  const delay = dv * e.driver_vot_inr_per_hr;
  const fuel = (dc / e.co2_kg_per_litre_fuel) * e.fuel_price_inr_per_l;
  return { delay, fuel, fines: df, total: delay + fuel + df };
}

export const COST_FORMULA =
  "Cost of inaction = (vehicle-hours lost A − B) × value of time + (CO₂ A − B) ÷ CO₂ per litre × fuel price + (fines B − A). " +
  "Accumulated from each run's 5-minute series up to the replay time; negative means the status quo is cheaper so far.";

export function inr(n: number): string {
  const s = Math.round(Math.abs(n)).toLocaleString("en-IN");
  return `${n < 0 ? "−" : ""}₹${s}`;
}
