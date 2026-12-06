import { expect, test, type Page } from "@playwright/test";

const API = "http://localhost:8000";
const SHOTS = "e2e/screenshots";

/** Wait until MapLibre has its style and visible tiles loaded (or give up quietly). */
async function mapIdle(page: Page, timeout = 30_000) {
  await page
    .waitForFunction(() => {
      const k = window.__kerbiq;
      return !!k && k.map.isStyleLoaded() && k.map.areTilesLoaded();
    }, undefined, { timeout })
    .catch(() => {});
}

test("app loads, map renders, demo bundle replays real run data", async ({ page }, info) => {
  const mobile = info.project.name === "mobile";
  const errors: string[] = [];
  page.on("pageerror", (e) => errors.push(e.message));

  const res = await page.goto("/");
  expect(res?.status()).toBe(200);
  await expect(page).toHaveTitle(/KerbIQ/);

  // Map canvas renders with a real size.
  const canvas = page.locator("canvas.maplibregl-canvas");
  await expect(canvas).toBeVisible();
  const box = await canvas.boundingBox();
  expect(box!.width).toBeGreaterThan(300);
  expect(box!.height).toBeGreaterThan(300);

  // Attribution is visible.
  await expect(page.locator(".maplibregl-ctrl-attrib").getByText(/OpenStreetMap/).first()).toBeVisible();

  // Empty state → load the demo bundle.
  await expect(page.getByTestId("empty-state")).toBeVisible();
  await mapIdle(page);
  await page.screenshot({ path: `${SHOTS}/${info.project.name}-empty.png` });
  await page.getByRole("button", { name: "Load demo bundle" }).click();
  await expect(page.getByTestId("empty-state")).toBeHidden();
  await expect(page.getByTestId("day-strip")).toBeVisible();

  // KPI readouts must equal the API's kpis.json for the run (no fabricated numbers).
  const demo = await (await page.request.get(`${API}/demo`)).json();
  const run = await (await page.request.get(`${API}/runs/${demo.default_run_id}`)).json();
  if (mobile) await page.getByRole("tab", { name: "Results" }).click();
  const kpis = page.locator('[data-testid="kpis"]:visible');
  await expect(kpis).toBeVisible();
  const served = kpis.locator("div", { hasText: "Deliveries completed" }).locator("dd .num");
  await expect(served).toHaveText(String(run.kpis.n_vehicles_served), { timeout: 5_000 });

  // Scrub to the 5-min bin with the most double-parking (picked from the API's
  // own timeseries), so the screenshot shows every stop type.
  const ts = await (await page.request.get(`${API}/runs/${demo.default_run_id}/timeseries`)).json();
  const bins = ts.bins as { bin_start_s: number; dp_count_mean: number }[];
  const peak = bins.reduce((best, b, i) => (b.dp_count_mean > bins[best].dp_count_mean ? i : best), 0);
  const strip = page.getByTestId("day-strip");
  const sb = (await strip.boundingBox())!;
  await page.mouse.click(sb.x + sb.width * ((peak + 0.5) / bins.length), sb.y + sb.height / 2);
  const hhmm = (s: number) => `${String(Math.floor(s / 3600)).padStart(2, "0")}:${String(Math.floor((s % 3600) / 60)).padStart(2, "0")}`;
  await expect(page.locator('[data-testid="clock"]:visible')).toHaveText(
    new RegExp(`^${hhmm(bins[peak].bin_start_s).slice(0, 4)}\\d$`),
  );
  // Stop counts shown at the playhead must equal the API's stops active at that time.
  const t = await page.getByTestId("day-strip").getAttribute("aria-valuenow");
  const stops = await (await page.request.get(`${API}/runs/${demo.default_run_id}/stops`)).json();
  const at = Number(t);
  const expected = { legal: 0, footpath: 0, double: 0 } as Record<string, number>;
  stops.mode.forEach((m: string, i: number) => {
    if (stops.t_start[i] <= at && stops.t_end[i] > at) expected[m]++;
  });
  if (mobile) await page.getByRole("tab", { name: "Layers" }).click();
  for (const m of ["legal", "footpath", "double"]) {
    await expect(page.locator(`[data-testid="stops-${m}"]:visible`)).toHaveText(String(expected[m]));
  }
  if (mobile) await page.getByRole("tab", { name: "Layers" }).click(); // collapse to show the map
  await page.mouse.move(2, 300); // dismiss chart tooltip
  await mapIdle(page);
  await page.waitForTimeout(800); // deck.gl elevation transition
  await page.screenshot({ path: `${SHOTS}/${info.project.name}.png` });

  if (mobile) {
    await page.getByRole("tab", { name: "Results" }).click();
    await page.waitForTimeout(500);
    await page.screenshot({ path: `${SHOTS}/${info.project.name}-sheet.png` });
  }

  expect(errors, `page errors: ${errors.join("\n")}`).toEqual([]);
});

test("API failure shows an error with retry", async ({ page }, info) => {
  test.skip(info.project.name === "mobile", "state is layout-independent");
  await page.route(`${API}/network`, (r) => r.fulfill({ status: 503, body: JSON.stringify({ detail: "network_edges.geojson not found" }) }));
  await page.goto("/");
  const err = page.getByTestId("api-error");
  await expect(err).toBeVisible({ timeout: 30_000 });
  await expect(err).toContainText("network_edges.geojson not found");
  await expect(err.getByRole("button", { name: "Try again" })).toBeVisible();
  await page.screenshot({ path: `${SHOTS}/${info.project.name}-error.png` });
  await page.unroute(`${API}/network`);
  await err.getByRole("button", { name: "Try again" }).click();
  await expect(err).toBeHidden();
});

test("Run simulates a scenario without a stored run and loads its results", async ({ page }, info) => {
  test.skip(info.project.name === "mobile", "same flow on both layouts");
  await page.goto("/");
  const runs = await (await page.request.get(`${API}/runs`)).json();
  const done = new Set(runs.filter((r: { status: string }) => r.status === "completed").map((r: { scenario_name: string }) => r.scenario_name));
  const scenarios = (await (await page.request.get(`${API}/scenarios`)).json()).scenarios as { name: string }[];
  const target = scenarios.find((s) => !done.has(s.name))?.name ?? scenarios[0].name;

  await page.getByTestId("scenario-select").selectOption(target);
  if (!done.has(target)) await expect(page.getByTestId("empty-state")).toContainText(target);
  await page.getByTestId("run-button").click();
  await expect(page.getByTestId("run-button")).toContainText("Simulating");
  const kpis = page.locator('[data-testid="kpis"]:visible');
  await expect(kpis).toBeVisible({ timeout: 60_000 });
  await expect(page.getByTestId("day-strip")).toBeVisible();
  await expect(page.getByTestId("run-button")).toContainText("Run");

  // The loaded run is a new completed run for that scenario, and its numbers match the API.
  const latest = (await (await page.request.get(`${API}/runs`)).json()).find(
    (r: { scenario_name: string; status: string }) => r.scenario_name === target && r.status === "completed",
  );
  const detail = await (await page.request.get(`${API}/runs/${latest.run_id}`)).json();
  await expect(kpis.locator("div", { hasText: "Deliveries completed" }).locator("dd .num")).toHaveText(
    String(detail.kpis.n_vehicles_served),
  );
});

for (const [w, h] of [[360, 740], [820, 1180], [1024, 768], [1280, 800], [1440, 900]] as const) {
  test(`no floating UI overlaps at ${w}x${h}`, async ({ page }, info) => {
    test.skip(info.project.name === "mobile", "viewport set explicitly");
    await page.setViewportSize({ width: w, height: h });
    await page.goto("/");
    await page.getByRole("button", { name: "Load demo bundle" }).click();
    await expect(page.getByTestId("day-strip")).toBeVisible();
    await page.locator(".maplibregl-ctrl-attrib").waitFor({ timeout: 30_000 });
    const clash = await page.evaluate(() => {
      const box = (el: Element) => el.getBoundingClientRect();
      const visible = (sel: string) => [...document.querySelectorAll(sel)].filter((e) => box(e).width > 0 && box(e).height > 0);
      const els = [
        ...visible(".maplibregl-ctrl-attrib"),
        ...visible('[role="banner"]'),
        ...visible('[role="complementary"]'),
        ...visible('[data-testid="timeline"]'),
        ...visible('[data-testid="mobile-sheet"]'),
      ];
      const out: string[] = [];
      for (let i = 0; i < els.length; i++)
        for (let j = i + 1; j < els.length; j++) {
          const a = box(els[i]);
          const b = box(els[j]);
          if (a.right > b.left + 0.5 && b.right > a.left + 0.5 && a.bottom > b.top + 0.5 && b.bottom > a.top + 0.5)
            out.push(`${els[i].className || els[i].getAttribute("role")} × ${els[j].getAttribute("data-testid") ?? els[j].getAttribute("role")}`);
        }
      const offscreen = els.filter((e) => box(e).left < -0.5 || box(e).right > innerWidth + 0.5).length;
      return { out, offscreen };
    });
    expect(clash.out).toEqual([]);
    expect(clash.offscreen).toBe(0);
  });
}
