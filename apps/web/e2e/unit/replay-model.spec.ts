/**
 * Unit tests for pure replay modules (no browser). Sample data here is
 * synthetic and labelled as such; it never reaches the app.
 */
import { expect, test } from "@playwright/test";
import { activeTrips, classGroup, decodeTrajectories, type RawTrajectory } from "../../lib/replay/decode";
import { expectedVehicles, particlePosition, particlesForBin, roadGeometry } from "../../lib/replay/particles";
import { searchIntervals } from "../../lib/replay/searches";
import { lightAt } from "../../lib/map/sun";
import type { RoadDatum, SpeedMatrix, StopIndex } from "../../lib/map/derive";

const DAY = 21600;
const SAMPLE: RawTrajectory[] = [
  { vehicle_id: 1, vehicle_class: "lcv", t_s: [DAY + 10, DAY + 20, DAY + 40], lon: [77.6, 77.601, 77.602], lat: [12.98, 12.98, 12.981], state: [1, 1, 2] },
  { vehicle_id: 2, vehicle_class: "cargobike", t_s: [DAY + 30, DAY + 90], lon: [77.61, 77.611], lat: [12.99, 12.99], state: [1, 2] },
  { vehicle_id: 3, vehicle_class: "mcv", t_s: [DAY + 5], lon: [77.6], lat: [12.98], state: [2] }, // single point: skipped
];

test("decodeTrajectories flattens paths into aligned typed arrays", () => {
  const b = decodeTrajectories(SAMPLE, DAY);
  expect(b.length).toBe(2);
  expect(Array.from(b.startIndices)).toEqual([0, 3]);
  expect(b.timestamps.length).toBe(5);
  expect(b.positions.length).toBe(10);
  expect(Array.from(b.timestamps)).toEqual([10, 20, 40, 30, 90]);
  expect(b.positions[2 * 3]).toBeCloseTo(77.61, 9); // Float64: no metre-scale rounding
  expect(Array.from(b.tStart)).toEqual([10, 30]);
  expect(Array.from(b.tEnd)).toEqual([40, 90]);
  // time monotonic within each path
  for (let p = 0; p < b.length; p++) {
    const e = p + 1 < b.length ? b.startIndices[p + 1] : b.timestamps.length;
    for (let i = b.startIndices[p] + 1; i < e; i++) expect(b.timestamps[i]).toBeGreaterThanOrEqual(b.timestamps[i - 1]);
  }
});

test("class groups fold non-motorised classes together", () => {
  expect(classGroup("lcv")).toBe("lcv");
  expect(classGroup("cargobike")).toBe("nonmotor");
  expect(classGroup("handcart")).toBe("nonmotor");
});

test("activeTrips counts vehicles moving at t", () => {
  const b = decodeTrajectories(SAMPLE, DAY);
  expect(activeTrips(b, 0)).toBe(0);
  expect(activeTrips(b, 35)).toBe(2);
  expect(activeTrips(b, 60)).toBe(1);
  expect(activeTrips(b, 90)).toBe(0); // end is exclusive
});

const ROAD: RoadDatum = { index: 0, key: "1-2-0", path: [[77.6, 12.98], [77.601, 12.98]], highway: "residential", freeFlowKmh: 20, lengthM: 108 };

test("background traffic follows Little's law", () => {
  expect(expectedVehicles(400, 20, 1000)).toBeCloseTo(20); // 400 veh/h at 20 km/h = 20 veh/km
  expect(expectedVehicles(0, 20, 1000)).toBe(0);
  expect(expectedVehicles(100, 0, 1000)).toBe(0);
  const geo = roadGeometry([ROAD]);
  expect(geo.lengthM[0]).toBeGreaterThan(100);
  expect(geo.lengthM[0]).toBeLessThan(115);
  const speeds: SpeedMatrix = { nBins: 1, binS: 300, start: DAY, ratios: Float32Array.from([1]), flows: Float32Array.from([3700]) };
  // 3700 veh/h / 20 km/h * ~0.108 km ≈ 20 vehicles
  const ps = particlesForBin([ROAD], geo, speeds, speeds.flows!, 0, 1);
  expect(ps.length).toBeGreaterThanOrEqual(19);
  expect(ps.length).toBeLessThanOrEqual(21);
  expect(particlesForBin([ROAD], geo, speeds, speeds.flows!, 0, 0.25).length).toBeLessThanOrEqual(Math.ceil(ps.length * 0.25));
  // deterministic and stays on the link
  expect(particlesForBin([ROAD], geo, speeds, speeds.flows!, 0, 1)).toEqual(ps);
  for (const p of ps) {
    const [x, y] = particlePosition(p, 1234, [ROAD], geo, 20);
    expect(x).toBeGreaterThanOrEqual(77.6 - 1e-9);
    expect(x).toBeLessThanOrEqual(77.601 + 1e-9);
    expect(y).toBeCloseTo(12.98, 9);
  }
});

test("searching intervals run from arrival to first stop and skip zero-length", () => {
  const b = decodeTrajectories(SAMPLE, DAY);
  const stops: StopIndex = {
    n: 2,
    mode: Uint8Array.from([0, 2]),
    start: Float64Array.from([DAY + 40, DAY + 150]),
    end: Float64Array.from([DAY + 400, DAY + 600]),
    position: [[0, 0], [0, 0]],
    vehicleId: Int32Array.from([1, 2]),
    vehicleClass: ["lcv", "cargobike"],
  };
  const s = searchIntervals(b, stops);
  expect(s.start.length).toBe(1); // vehicle 1 parked on arrival
  expect(s.start[0]).toBe(DAY + 90);
  expect(s.end[0]).toBe(DAY + 150);
  expect(s.position[0][0]).toBeCloseTo(77.611, 9);
});

test("ambient light: night, day and golden hour", () => {
  expect(lightAt(2 * 3600).day).toBe(0);
  expect(lightAt(13 * 3600).day).toBe(1);
  expect(lightAt(21 * 3600).day).toBe(0);
  expect(lightAt(17.9 * 3600).golden).toBeGreaterThan(0.9);
  expect(lightAt(13 * 3600).golden).toBeLessThan(0.01);
});
