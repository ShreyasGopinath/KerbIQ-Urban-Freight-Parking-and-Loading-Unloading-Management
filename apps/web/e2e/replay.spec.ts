/**
 * Replay acceptance: plays 30 simulated minutes, asserts the playhead advances
 * with no console errors, and captures the baseline peak hour. Everything
 * asserted comes from the API; nothing is injected.
 */
import { expect, test, type Page } from "@playwright/test";
import { writeFileSync } from "node:fs";

const API = "http://localhost:8000";
const SHOTS = "e2e/screenshots";

async function loadDemo(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Load demo bundle" }).click();
  await expect(page.getByTestId("day-strip")).toBeVisible();
  await page.waitForFunction(() => (window.__kerbiq?.animator.stats().frames ?? 0) > 0);
}

const now = (page: Page) => page.getByTestId("day-strip").getAttribute("aria-valuenow").then(Number);

async function seekTo(page: Page, t: number, start: number, end: number) {
  const sb = (await page.getByTestId("day-strip").boundingBox())!;
  await page.mouse.click(sb.x + sb.width * ((t - start) / (end - start)), sb.y + sb.height / 2);
  await page.mouse.move(2, 300);
}

test("plays 30 simulated minutes with no console errors", async ({ page }, info) => {
  test.skip(info.project.name === "mobile", "layout-independent");
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(`pageerror: ${e.message}`));
  page.on("console", (m) => {
    if (m.type() === "error") errors.push(`console: ${m.text()}`);
  });
  await loadDemo(page);
  const t0 = await now(page);
  await page.keyboard.press("+"); // 60x -> 180x (smooth ramp)
  await expect(page.getByTestId("rate")).toHaveText("180×", { timeout: 5_000 });
  await page.keyboard.press("Space");
  await expect.poll(() => now(page), { timeout: 30_000, intervals: [250] }).toBeGreaterThanOrEqual(t0 + 30 * 60);
  await page.keyboard.press("Space");
  const t1 = await now(page);
  const frames = await page.evaluate(() => window.__kerbiq!.animator.stats().frames);
  expect(t1 - t0).toBeGreaterThanOrEqual(1800);
  expect(frames).toBeGreaterThan(30);
  expect(errors, errors.join("\n")).toEqual([]);
});

test("baseline peak hour shows double-parking ripples; congestion reported from data", async ({ page }, info) => {
  test.skip(info.project.name === "mobile", "screenshots taken at desktop size; mobile covered by smoke");
  await loadDemo(page);
  const demo = await (await page.request.get(`${API}/demo`)).json();
  const run = demo.default_run_id as string;
  const ts = await (await page.request.get(`${API}/runs/${run}/timeseries`)).json();
  const bins = ts.bins as { bin_start_s: number; dp_count_mean: number }[];
  const start = bins[0].bin_start_s;
  const end = start + bins.length * ts.bin_s;

  // Peak hour = clock hour with the most double-parking (sum of 5-min means).
  const byHour = new Map<number, number>();
  for (const b of bins) byHour.set(Math.floor(b.bin_start_s / 3600), (byHour.get(Math.floor(b.bin_start_s / 3600)) ?? 0) + b.dp_count_mean);
  const peakHour = [...byHour.entries()].sort((a, b) => b[1] - a[1])[0][0];

  // Within it, a moment when a double-parked vehicle is actually present (from /stops).
  const stops = await (await page.request.get(`${API}/runs/${run}/stops`)).json();
  const dp = stops.mode
    .map((m: string, i: number) => ({ m, i }))
    .filter(({ m, i }: { m: string; i: number }) => m === "double" && stops.t_end[i] > peakHour * 3600 && stops.t_start[i] < (peakHour + 1) * 3600)
    .map(({ i }: { i: number }) => i);
  expect(dp.length, "baseline peak hour has double-parking events").toBeGreaterThan(0);
  const k = dp[0];
  const t = Math.max(stops.t_start[k], peakHour * 3600) + 30;

  // Congested links: lowest speed ratio over the whole run, straight from the API.
  const sp = await (await page.request.get(`${API}/runs/${run}/edge-speeds`)).json();
  let minRatio = 1;
  for (const e of sp.edges) for (const r of e.ratio) if (r !== null && r < minRatio) minRatio = r;
  const congested = minRatio < 0.75;

  await seekTo(page, t, start, end);
  await expect.poll(() => page.evaluate(() => window.__kerbiq!.animator.stats().doubleParked)).toBeGreaterThan(0);
  await page.waitForTimeout(700);
  await page.screenshot({ path: `${SHOTS}/replay-peak-overview.png` });

  // Close-up on the double-parked vehicle.
  await page.evaluate(([lon, lat]) => {
    window.__kerbiq!.map.jumpTo({ center: [lon, lat], zoom: 17.6, pitch: 55, bearing: -30 });
  }, [stops.lon[k], stops.lat[k]]);
  await page.waitForFunction(() => window.__kerbiq!.map.areTilesLoaded(), undefined, { timeout: 20_000 }).catch(() => {});
  await page.waitForTimeout(900);
  await page.screenshot({ path: `${SHOTS}/replay-peak-closeup.png` });

  const stats = await page.evaluate(() => window.__kerbiq!.animator.stats());
  const report = {
    run,
    peakHour: `${String(peakHour).padStart(2, "0")}:00`,
    screenshotTime: t,
    doubleParkedEventsInPeakHour: dp.length,
    doubleParkedDrawn: stats.doubleParked,
    activeTrips: stats.activeTrips,
    backgroundParticles: stats.particles,
    minSpeedRatio: Math.round(minRatio * 1000) / 1000,
    congestedLinksPresent: congested,
    note: congested ? "Congested links present" : "No link drops below speed ratio 0.75 in this run: nothing to show as congested.",
  };
  writeFileSync(`${SHOTS}/replay-peak-report.json`, JSON.stringify(report, null, 2));
  info.annotations.push({ type: "congestion", description: report.note });
  expect(stats.doubleParked).toBeGreaterThan(0);
});
