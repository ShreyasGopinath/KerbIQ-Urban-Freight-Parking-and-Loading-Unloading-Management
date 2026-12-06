/** Unit tests for Pareto brush filtering and encodings (synthetic sample trials). */
import { expect, test } from "@playwright/test";
import { giniColor, GINI_RAMP, NO_FILTERS, passes, revenueRadius } from "../../lib/pareto/model";
import type { ParetoTrial } from "../../lib/api/types";

const trial = (delay: number, co2: number, gini: number, cost = 1000): ParetoTrial => ({
  trial: 0, pareto: true, feasible: true, compliance_rate: 0.7, total_cost_inr: cost, params: {}, scenario_yaml: "", replay_run_id: null, revenue_inr: 0,
  objectives: { mean_delay_s: delay, co2_kg: co2, dp_minutes_total: 10, net_city_benefit_inr: -5, equity_gini_dwell: gini },
});

test("filters combine scatter rectangle and axis ranges with AND", () => {
  const t = trial(24, 70, 0.5);
  expect(passes(t, NO_FILTERS)).toBe(true);
  expect(passes(t, { rect: { x: [20, 25], y: [60, 80] }, axes: {} })).toBe(true);
  expect(passes(t, { rect: { x: [25, 30], y: [60, 80] }, axes: {} })).toBe(false);
  expect(passes(t, { rect: null, axes: { gini: [0.6, 0.4] } })).toBe(true); // reversed range ok
  expect(passes(t, { rect: { x: [20, 25], y: [60, 80] }, axes: { cost: [0, 500] } })).toBe(false);
});

test("equity ramp is ordered and revenue area scales with sqrt", () => {
  expect(giniColor(0.1, 0.1, 0.9)).toBe(GINI_RAMP[0]);
  expect(giniColor(0.9, 0.1, 0.9)).toBe(GINI_RAMP[GINI_RAMP.length - 1]);
  expect(revenueRadius(0, 100)).toBe(3.5);
  const r1 = revenueRadius(25, 100) - 3.5;
  const r2 = revenueRadius(100, 100) - 3.5;
  expect(r2 / r1).toBeCloseTo(2, 5);
});
