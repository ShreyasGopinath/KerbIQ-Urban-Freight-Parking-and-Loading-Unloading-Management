/**
 * Frame-rate measurement (PERF=1 pnpm exec playwright test --project=perf).
 * Records requestAnimationFrame intervals while the camera is panned and
 * zoomed with real pointer/wheel input, with all layers on and replay playing.
 */
import { expect, test, type Page } from "@playwright/test";
import { writeFileSync } from "node:fs";

interface Stats { frames: number; seconds: number; meanFps: number; p50Ms: number; p95Ms: number; p99Ms: number; over16_7: number; over33: number }

async function record(page: Page, action: () => Promise<void>): Promise<Stats> {
  await page.evaluate(() => {
    // A generation counter guarantees only one sampling loop is ever alive.
    const w = window as unknown as { __ft: number[]; __gen: number };
    const gen = (w.__gen = (w.__gen ?? 0) + 1);
    w.__ft = [];
    const loop = (t: number) => {
      if (w.__gen !== gen) return;
      w.__ft.push(t);
      requestAnimationFrame(loop);
    };
    requestAnimationFrame(loop);
  });
  await action();
  const ts: number[] = await page.evaluate(() => {
    const w = window as unknown as { __ft: number[]; __gen: number };
    w.__gen += 1;
    return w.__ft;
  });
  const d = ts.slice(1).map((t, i) => t - ts[i]).sort((a, b) => a - b);
  const q = (p: number) => d[Math.min(d.length - 1, Math.floor(p * d.length))];
  const seconds = (ts[ts.length - 1] - ts[0]) / 1000;
  return {
    frames: d.length,
    seconds: +seconds.toFixed(2),
    meanFps: +(d.length / seconds).toFixed(1),
    p50Ms: +q(0.5).toFixed(1),
    p95Ms: +q(0.95).toFixed(1),
    p99Ms: +q(0.99).toFixed(1),
    over16_7: +(d.filter((x) => x > 16.7 * 1.25).length / d.length).toFixed(3),
    over33: +(d.filter((x) => x > 33.4).length / d.length).toFixed(3),
  };
}

async function panZoom(page: Page) {
  const cx = 720, cy = 450;
  for (let round = 0; round < 3; round++) {
    await page.mouse.move(cx, cy);
    await page.mouse.down();
    for (let i = 0; i < 40; i++) await page.mouse.move(cx + Math.sin(i / 6) * 220, cy + i * 3, { steps: 1 });
    await page.mouse.up();
    for (let i = 0; i < 12; i++) {
      await page.mouse.wheel(0, round % 2 ? 90 : -90);
      await page.waitForTimeout(30);
    }
  }
}

test("pan/zoom frame rate with all layers on", async ({ page }) => {
  test.setTimeout(180_000);
  await page.goto("/");
  await page.waitForFunction(() => window.__kerbiq?.map.loaded());
  await page.getByRole("button", { name: "Load demo bundle" }).click();
  await expect(page.getByTestId("day-strip")).toBeVisible();
  await page.waitForFunction(() => window.__kerbiq!.map.areTilesLoaded(), undefined, { timeout: 30_000 }).catch(() => {});
  const renderer = await page.evaluate(() => {
    const gl = document.createElement("canvas").getContext("webgl2");
    const ext = gl?.getExtension("WEBGL_debug_renderer_info");
    return ext ? String(gl!.getParameter(ext.UNMASKED_RENDERER_WEBGL)) : "unknown";
  });

  const idle = await record(page, () => page.waitForTimeout(3000));
  const panZoomPaused = await record(page, () => panZoom(page));
  await page.getByTestId("play").click();
  const panZoomPlaying = await record(page, () => panZoom(page));
  await page.getByTestId("play").click();

  // Same interaction with the deck.gl layers hidden, for comparison.
  for (const id of ["roads", "bays", "stops", "pois"]) await page.getByTestId(`toggle-${id}`).click();
  const basemapOnly = await record(page, () => panZoom(page));

  const report = { renderer, viewport: "1440x900", idle, panZoomPaused, panZoomPlaying, basemapOnly };
  writeFileSync("e2e/screenshots/perf.json", JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
});

/**
 * STRESS FIXTURE (test-only, synthetic): real runs peak at ~4 moving vehicles,
 * so to measure 3,000 active trajectories this test replaces the trajectories
 * response with 3,000 copies of the run's real trips (real paths), each
 * time-stretched to span T ± 5 min so all are active while measuring. It
 * never reaches the app outside this test.
 */
test("replay frame rate with 3,000 active trajectories (synthetic stress fixture)", async ({ page }) => {
  test.setTimeout(180_000);
  const T = 12 * 3600;
  await page.context().route(/\/runs\/[^/]+\/trajectories$/, async (route) => {
    const res = await route.fetch();
    const body = await res.json();
    const real = (body.vehicles as { t_s: number[]; vehicle_id: number }[]).filter((v) => v.t_s.length >= 2);
    const SPAN = 600; // each copy spans [T - 300 s, T + 300 s]
    const vehicles = Array.from({ length: 3000 }, (_, i) => {
      const v = real[i % real.length];
      const t0 = v.t_s[0];
      const dur = Math.max(v.t_s[v.t_s.length - 1] - t0, 1);
      const offset = ((i * 37) % 60) - 30; // stagger heads along their paths
      return { ...v, vehicle_id: 1_000_000 + i, t_s: v.t_s.map((t) => T - SPAN / 2 + offset + ((t - t0) / dur) * SPAN) };
    });
    await route.fulfill({ response: res, json: { ...body, n_vehicles: vehicles.length, vehicles } });
  });
  await page.goto("/");
  await page.waitForFunction(() => window.__kerbiq?.map.loaded());
  await page.getByRole("button", { name: "Load demo bundle" }).click();
  await expect(page.getByTestId("day-strip")).toBeVisible();
  const sb = (await page.getByTestId("day-strip").boundingBox())!;
  await page.mouse.click(sb.x + sb.width * ((T - 21600) / (79200 - 21600)), sb.y + sb.height / 2);
  await expect
    .poll(() => page.evaluate(() => window.__kerbiq!.animator.stats().activeTrips), { timeout: 20_000 })
    .toBeGreaterThanOrEqual(2900);
  for (let i = 0; i < 3; i++) await page.keyboard.press("-"); // 60x -> 1x: trips stay active while measuring
  await expect(page.getByTestId("rate")).toHaveText("1×", { timeout: 5_000 });
  await page.mouse.move(720, 450);
  await page.keyboard.press("Space");
  const active = await page.evaluate(() => window.__kerbiq!.animator.stats().activeTrips);
  const playingIdle = await record(page, () => page.waitForTimeout(3000));
  const playingPanZoom = await record(page, () => panZoom(page));
  const lowPowerToggle = page.getByTestId("toggle-lowpower");
  await lowPowerToggle.click();
  const lowPowerPanZoom = await record(page, () => panZoom(page));
  await lowPowerToggle.click();
  const after = await page.evaluate(() => window.__kerbiq!.animator.stats());
  const report = { fixture: "3,000 time-shifted copies of real trips (test-only)", activeAtStart: active, activeAtEnd: after.activeTrips, particles: after.particles, playingIdle, playingPanZoom, lowPowerPanZoom };
  writeFileSync("e2e/screenshots/perf-3000.json", JSON.stringify(report, null, 2));
  console.log(JSON.stringify(report, null, 2));
  expect(after.activeTrips).toBeGreaterThanOrEqual(2900);
});
