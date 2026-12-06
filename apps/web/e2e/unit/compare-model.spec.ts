/** Unit tests for the cost-of-inaction maths (synthetic, labelled sample bins). */
import { expect, test } from "@playwright/test";
import { costOfInaction, cumulative, inr } from "../../lib/compare/costOfInaction";

const E = { driver_vot_inr_per_hr: 200, fuel_price_inr_per_l: 90, co2_kg_per_litre_fuel: 2.68 };
const A = [
  { bin_start_s: 0, veh_hours_lost: 1, co2_kg: 2.68, fines_inr: 0 },
  { bin_start_s: 300, veh_hours_lost: 1, co2_kg: 2.68, fines_inr: 0 },
];
const B = [
  { bin_start_s: 0, veh_hours_lost: 0.5, co2_kg: 0, fines_inr: 500 },
  { bin_start_s: 300, veh_hours_lost: 0.5, co2_kg: 0, fines_inr: 0 },
];

test("cost of inaction accumulates delay, fuel and fines forgone", () => {
  const c = costOfInaction(cumulative(A), cumulative(B), E, 600, 0, 300);
  expect(c.delay).toBeCloseTo(1 * 200); // 2 - 1 veh-h
  expect(c.fuel).toBeCloseTo(2 * 90); // 5.36 kg / 2.68 = 2 L
  expect(c.fines).toBeCloseTo(500);
  expect(c.total).toBeCloseTo(200 + 180 + 500);
});

test("prorates the current bin and is zero before the day starts", () => {
  expect(costOfInaction(cumulative(A), cumulative(B), E, -10, 0, 300).total).toBe(0);
  const half = costOfInaction(cumulative(A), cumulative(B), E, 150, 0, 300);
  expect(half.delay).toBeCloseTo(0.25 * 200);
  expect(half.fines).toBeCloseTo(250);
});

test("negative when the status quo is cheaper; older runs without series count as zero", () => {
  const c = costOfInaction(cumulative(B), cumulative(A), E, 600, 0, 300);
  expect(c.total).toBeLessThan(0);
  const none = costOfInaction(cumulative([{ bin_start_s: 0 }]), cumulative([{ bin_start_s: 0 }]), E, 300, 0, 300);
  expect(none.total).toBe(0);
  expect(inr(-1234567)).toBe("−₹12,34,567");
});
