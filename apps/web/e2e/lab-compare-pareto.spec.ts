/**
 * Flows for Policy Lab, Compare and the Pareto Explorer, against the real API
 * and the precomputed demo bundle (`make demo-full`). Screenshots of every
 * screen are written to e2e/screenshots/.
 */
import { expect, test, type Page } from "@playwright/test";

const API = "http://localhost:8000";
const SHOTS = "e2e/screenshots";

async function shot(page: Page, name: string, project: string) {
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${SHOTS}/${name}-${project}.png` });
}

test.describe("Policy Lab", () => {
  test("validates inline, runs with progress, guards unsaved edits, hands off to replay", async ({ page }, info) => {
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    await page.goto("/lab");
    await page.getByTestId("preset-offpeak").click();
    await expect(page.getByTestId("policy-offpeak")).toBeVisible();
    await shot(page, "lab", info.project.name);

    // Inline validation: out-of-range value blocks Run with a message under the field.
    const field = page.getByTestId("field-policies.0.params.shift_fraction");
    await field.fill("2");
    await expect(page.getByTestId("error-policies.0.params.shift_fraction")).toContainText("at most 1");
    await expect(page.getByTestId("lab-run")).toBeDisabled();
    await field.fill("0.4");
    await expect(page.getByTestId("error-policies.0.params.shift_fraction")).toHaveCount(0);
    await page.getByTestId("field-name").fill("e2e_offpeak_40");

    // Unsaved-changes guard: leaving shows an inline banner, Stay keeps the edits.
    if (info.project.name === "desktop") {
      await page.getByTestId("nav-compare").click();
      await expect(page.getByTestId("unsaved-banner")).toBeVisible();
      await expect(page).toHaveURL(/\/lab$/);
      await page.getByRole("button", { name: "Stay and keep editing" }).click();
      await expect(page.getByTestId("unsaved-banner")).toHaveCount(0);
    }

    // Run with 1 seed: progress ring, then Replay hands the run to the replay page.
    await page.getByRole("radio", { name: "1 seed" }).click();
    await expect(page.getByTestId("lab-run")).toBeEnabled({ timeout: 10_000 });
    await page.getByTestId("lab-run").click();
    await expect(page.getByTestId("progress-ring")).toBeVisible();
    await expect(page.getByTestId("lab-replay")).toBeVisible({ timeout: 60_000 });
    await expect(page.getByTestId("progress-ring")).toHaveAttribute("aria-valuenow", "1");
    await page.getByTestId("lab-replay").click();
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByTestId("day-strip")).toBeVisible({ timeout: 30_000 });
    expect(errors).toEqual([]);
  });
});

test.describe("Compare", () => {
  test("split replay shares camera and clock; deltas, counter and waterfall come from the API", async ({ page }, info) => {
    await page.goto("/compare?a=demo_batch_baseline&b=demo_batch_combined_example");
    await expect(page.getByTestId("pane-A").locator("canvas.maplibregl-canvas")).toBeVisible();
    await expect(page.getByTestId("pane-B").locator("canvas.maplibregl-canvas")).toBeVisible();
    await expect(page.getByTestId("day-strip")).toBeVisible({ timeout: 30_000 });

    // Delta cards: paired 20-seed CI, numbers equal to /compare.
    const cmp = await (await page.request.get(`${API}/compare?a=demo_batch_baseline&b=demo_batch_combined_example`)).json();
    const dp = cmp.kpis.dp_minutes_total;
    expect(dp.method).toBe("paired");
    expect(dp.n).toBe(20);
    await expect(page.getByTestId("delta-cards")).toContainText("paired over 20 common seeds");
    await expect(page.getByTestId("delta-dp_minutes_total")).toContainText(Math.abs(dp.diff).toFixed(1));

    // Cost of inaction ticks with the shared clock.
    const total = page.getByTestId("coi-total");
    await expect(total).toBeVisible();
    const sb = (await page.getByTestId("day-strip").boundingBox())!;
    await page.mouse.click(sb.x + sb.width * 0.2, sb.y + sb.height / 2);
    const early = await total.textContent();
    await page.mouse.click(sb.x + sb.width * 0.95, sb.y + sb.height / 2);
    await expect(total).not.toHaveText(early ?? "");

    // Waterfall for the composite scenario; contributions sum to full - baseline (API).
    await expect(page.getByTestId("waterfall")).toBeVisible();
    const ab = await (await page.request.get(`${API}/demo/ablation`)).json();
    const sum = Object.values(ab.shapley.dp_minutes_total as Record<string, number>).reduce((a, b) => a + b, 0);
    expect(sum).toBeCloseTo(ab.full.dp_minutes_total - ab.baseline.dp_minutes_total, 6);

    // Shared camera: a drag on A moves B identically.
    if (info.project.name === "desktop") {
      const a = (await page.getByTestId("pane-A").boundingBox())!;
      await page.mouse.move(a.x + a.width / 2, a.y + a.height / 2);
      await page.mouse.down();
      await page.mouse.move(a.x + a.width / 2 + 120, a.y + a.height / 2 + 40, { steps: 8 });
      await page.mouse.up();
      await page.waitForTimeout(300);
      const [ca, cb] = await page.evaluate(() => (window.__kerbiqMaps ?? []).map((m) => m.getCenter().toArray()));
      expect(cb[0]).toBeCloseTo(ca[0], 6);
      expect(cb[1]).toBeCloseTo(ca[1], 6);
    }
    await page.mouse.move(2, 2);
    await shot(page, "compare", info.project.name);
  });
});

test.describe("Pareto Explorer", () => {
  test("trials arrive in order; brushing filters; point to replay in under 3 clicks", async ({ page }, info) => {
    const study = await (await page.request.get(`${API}/demo/pareto`)).json();
    const target = study.trials.find((t: { pareto: boolean; replay_run_id: string | null }) => t.pareto && t.replay_run_id);
    expect(target, "a Pareto point with a precomputed replay").toBeTruthy();

    await page.goto("/pareto");
    await expect(page.getByTestId("arrival-counter")).toHaveText(`Trial ${study.n_trials} of ${study.n_trials}`, { timeout: 20_000 });
    await expect(page.getByTestId("match-count")).toHaveText(`${study.n_trials} of ${study.n_trials} match`);

    if (info.project.name === "desktop") {
      // Axis brush on "Mean delay" keeps a band of trials.
      await page.getByTestId("parallel-coords").scrollIntoViewIfNeeded();
      const axis = (await page.getByTestId("axis-brush-delay").boundingBox())!;
      await page.mouse.move(axis.x + axis.width / 2, axis.y + axis.height * 0.1);
      await page.mouse.down();
      await page.mouse.move(axis.x + axis.width / 2, axis.y + axis.height * 0.55, { steps: 6 });
      await page.mouse.up();
      const n = Number((await page.getByTestId("match-count").textContent())!.split(" ")[0]);
      expect(n).toBeGreaterThan(0);
      expect(n).toBeLessThan(study.n_trials);
      await shot(page, "pareto-brushed", info.project.name);
      await page.getByTestId("clear-filters").click();
      await expect(page.getByTestId("match-count")).toHaveText(`${study.n_trials} of ${study.n_trials} match`);
    }

    // Acceptance: Pareto point -> replay in < 3 clicks (here: 2).
    let clicks = 0;
    // Points can overlap; dispatch the click to this exact point (still one user click).
    await page.getByTestId(`point-${target.trial}`).dispatchEvent("click");
    clicks++;
    await expect(page.getByTestId("trial-panel")).toContainText(`Trial ${target.trial}`);
    await page.evaluate(() => document.querySelector("[data-testid=pareto]")?.scrollTo(0, 0));
    await shot(page, "pareto", info.project.name);
    await page.getByTestId("replay-policy").click();
    clicks++;
    await expect(page).toHaveURL(/\/$/);
    await expect(page.getByTestId("day-strip")).toBeVisible({ timeout: 30_000 });
    await expect(page.getByTestId("scenario-select")).toBeVisible();
    expect(clicks).toBeLessThan(3);
    await expect(page.getByTestId("scenario-select")).toHaveValue(`Pareto trial ${target.trial}`);
    if (info.project.name === "mobile") await page.getByRole("tab", { name: "Results" }).click();
    await expect(page.locator('[data-testid="kpis"]:visible')).toBeVisible({ timeout: 30_000 });
    if (info.project.name === "mobile") await page.getByRole("tab", { name: "Results" }).click();
    await page.waitForTimeout(1200);
    await shot(page, "pareto-replay", info.project.name);
  });

  test("Open in Policy Lab loads the trial's scenario into the builder", async ({ page }, info) => {
    test.skip(info.project.name === "mobile", "same flow on both layouts");
    const study = await (await page.request.get(`${API}/demo/pareto`)).json();
    const t = study.trials.find((x: { pareto: boolean }) => x.pareto);
    await page.goto("/pareto");
    await page.getByTestId("arrival-counter").filter({ hasText: `of ${study.n_trials}` }).waitFor();
    await page.getByTestId(`point-${t.trial}`).dispatchEvent("click");
    await page.getByTestId("open-in-lab").click();
    await expect(page).toHaveURL(/\/lab$/);
    await expect(page.getByTestId("field-name")).toHaveValue(`pareto_trial_${t.trial}`);
    await expect(page.getByTestId("builder")).toContainText("Static loading zones");
  });
});
