/**
 * Kerb Inspector, Impact Report, Demo Mode (online and fully offline) and
 * accessibility checks. Screenshots go to e2e/screenshots/.
 */
import { expect, test, type Page } from "@playwright/test";

const API = "http://localhost:8000";
const SHOTS = "e2e/screenshots";
const A = "demo_batch_baseline";
const B = "demo_batch_combined_example";

async function shot(page: Page, name: string, project: string) {
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${SHOTS}/${name}-${project}.png` });
}

async function loadDemo(page: Page) {
  await page.goto("/");
  await page.getByRole("button", { name: "Load demo bundle" }).click();
  await expect(page.getByTestId("day-strip")).toBeVisible({ timeout: 30_000 });
}

test.describe("Kerb Inspector", () => {
  test("opens from the busiest-bays list by keyboard, shows API figures, Esc returns focus", async ({ page }, info) => {
    await loadDemo(page);
    const busy = await (await page.request.get(`${API}/runs/${A}/bays-busiest?limit=5`)).json();
    const prof = await (await page.request.get(`${API}/runs/${A}/bays/${busy.bays[0].bay_id}/profile`)).json();
    if (info.project.name === "mobile") await page.getByRole("tab", { name: "Layers" }).click();
    const opener = page.locator('[data-testid="busiest-bays"]:visible button').first();
    await opener.focus();
    await page.keyboard.press("Enter");
    const drawer = page.getByTestId("kerb-inspector");
    await expect(drawer).toBeVisible();
    await expect(page.locator("#inspector-h")).toBeFocused();
    await expect(drawer).toContainText(`₹${prof.revenue_inr.toFixed(0)}`);
    await expect(drawer).toContainText(`${prof.seeds.length} simulated days`);
    await expect(drawer.getByRole("grid")).toBeVisible();
    await shot(page, "inspector", info.project.name);
    await page.keyboard.press("Escape");
    await expect(drawer).toHaveCount(0);
    await expect(opener).toBeFocused();
  });

  test("'What if I convert this bay?' creates a Policy Lab draft with the bay override", async ({ page }, info) => {
    test.skip(info.project.name === "mobile", "same flow on both layouts");
    await loadDemo(page);
    await page.locator('[data-testid="busiest-bays"] button').first().click();
    await page.getByTestId("convert-no-stopping").click();
    await expect(page).toHaveURL(/\/lab$/);
    await expect(page.getByTestId("bay-overrides")).toBeVisible();
    await expect(page.getByTestId("bay-overrides")).toContainText("No-stopping kerb");
  });
});

test.describe("Impact Report", () => {
  test("figures equal /impact; assumptions and limitations from the docs; print layout", async ({ page }, info) => {
    const imp = await (await page.request.get(`${API}/impact?a=${A}&b=${B}`)).json();
    await page.goto(`/report?a=${A}&b=${B}`);
    const net = imp.metrics.net_benefit;
    await expect(page.getByTestId("impact-net_benefit")).toContainText(Math.round(Math.abs(net.effect)).toLocaleString("en-IN"));
    await expect(page.getByTestId("impact-dp")).toContainText(Math.abs(imp.metrics.dp.effect).toFixed(1));
    await expect(page.getByTestId("card-B (policy)")).toContainText(imp.cards[B].config_sha256);
    await expect(page.getByTestId("assumptions")).toContainText("bay holds at most its largest single-class capacity");
    await expect(page.getByTestId("limitations")).toContainText("No local field count dataset");
    await expect(page.getByTestId("download-pdf")).toBeEnabled();
    await shot(page, "report", info.project.name);
    if (info.project.name === "desktop") {
      await page.emulateMedia({ media: "print" });
      await expect(page.getByTestId("download-pdf")).toBeHidden();
      await page.pdf({ path: `${SHOTS}/impact-report.pdf`, format: "A4", printBackground: true });
      await page.emulateMedia({ media: "screen" });
    }
  });
});

test.describe("Demo Mode", () => {
  test("plays scripted steps with data-resolved captions; Esc exits", async ({ page }, info) => {
    test.skip(info.project.name === "mobile", "screens covered at desktop; layout covered by ui-review");
    test.setTimeout(120_000);
    const base = await (await page.request.get(`${API}/runs/demo_baseline`)).json();
    await page.goto("/demo?autostart=1");
    const overlay = page.getByTestId("demo-overlay");
    await expect(overlay).toHaveAttribute("data-step", "chaos", { timeout: 15_000 });
    await expect(page.getByTestId("demo-caption")).toContainText(base.kpis.dp_minutes_total.toFixed(0));
    await expect(page.getByTestId("demo-caption")).not.toContainText("n/a");
    await expect(page.getByText("Whole day, seed").first()).toBeVisible({ timeout: 20_000 });
    await page.waitForTimeout(2500);
    await shot(page, "demo-chaos", info.project.name);
    await page.keyboard.press("ArrowRight");
    await expect(overlay).toHaveAttribute("data-step", "inaction");
    await expect(page).toHaveURL(/\/compare/);
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    await page.keyboard.press("ArrowRight");
    await expect(overlay).toHaveAttribute("data-step", "copilot");
    await expect(page.getByTestId("demo-copilot")).toContainText("No AI answer is generated here");
    await expect(page.getByTestId("demo-caption")).not.toHaveText("…", { timeout: 15_000 });
    await expect(page.getByTestId("demo-copilot").locator("dd").first()).toBeVisible({ timeout: 15_000 });
    await expect(page.getByTestId("demo-copilot")).not.toContainText("n/a");
    await expect(page.getByTestId("arrival-counter")).not.toHaveText(/^Trial 0 of 0$/, { timeout: 20_000 });
    await shot(page, "demo-copilot", info.project.name);
    await page.keyboard.press("Escape");
    await expect(overlay).toHaveCount(0);
  });

  test("works fully offline: no API, no internet tiles", async ({ page, context, request }, info) => {
    test.skip(info.project.name === "mobile", "desktop only");
    const bundle = await request.get("/demo-bundle/index.json");
    test.skip(!bundle.ok(), "offline bundle not built (run `make offline`; it is git-ignored)");
    test.setTimeout(120_000);
    // Block the API and every non-localhost:3000 request (tiles, fonts, style).
    await context.route(/^https?:\/\/(?!localhost:3000)/, (r) => r.abort("internetdisconnected"));
    await context.route(/localhost:8000/, (r) => r.abort("connectionrefused"));
    await page.goto("/demo?autostart=1");
    const overlay = page.getByTestId("demo-overlay");
    await expect(overlay).toHaveAttribute("data-step", "chaos", { timeout: 20_000 });
    await expect(page.getByTestId("demo-caption")).not.toContainText("n/a", { timeout: 15_000 });
    await expect(page.getByTestId("offline-basemap")).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId("day-strip")).toBeVisible();
    await page.waitForTimeout(3000);
    await shot(page, "demo-offline", info.project.name);
    await page.keyboard.press("ArrowRight");
    await expect(page.getByTestId("cost-of-inaction")).toBeVisible({ timeout: 20_000 });
    await expect(page.getByTestId("coi-total")).toBeVisible({ timeout: 20_000 });
    await page.keyboard.press("Escape");
  });
});

test.describe("Accessibility", () => {
  const PAGES = ["/", "/lab", "/compare", "/pareto", "/report", "/demo"];

  for (const path of PAGES) {
    test(`controls on ${path} have accessible names and visible focus`, async ({ page }, info) => {
      test.skip(info.project.name === "mobile", "desktop audit");
      await page.goto(path);
      if (path === "/") {
        await page.getByRole("button", { name: "Load demo bundle" }).click();
        await expect(page.getByTestId("day-strip")).toBeVisible({ timeout: 30_000 });
      }
      await expect(page.locator("#main")).toBeVisible();
      await page.waitForLoadState("networkidle");
      const unnamed = await page.evaluate(() =>
        [...document.querySelectorAll<HTMLElement>("button, a[href], input, select, textarea, [role=button], [role=switch], [role=slider], [role=tab], [role=radio]")]
          .filter((el) => el.offsetParent !== null || el.getClientRects().length > 0)
          .filter((el) => {
            const name =
              el.getAttribute("aria-label") ||
              el.getAttribute("aria-labelledby") ||
              el.getAttribute("title") ||
              (el.id && document.querySelector(`label[for="${el.id}"]`)?.textContent) ||
              el.closest("label")?.textContent ||
              el.textContent;
            return !name || !name.trim();
          })
          .map((el) => el.outerHTML.slice(0, 120)),
      );
      expect(unnamed, unnamed.join("\n")).toEqual([]);
      // Tab through the first controls: each focused element shows an outline or ring.
      const missing: string[] = [];
      for (let i = 0; i < 12; i++) {
        await page.keyboard.press("Tab");
        const r = await page.evaluate(() => {
          const el = document.activeElement as HTMLElement | null;
          if (!el || el === document.body) return null;
          const cs = getComputedStyle(el);
          const visible = (cs.outlineStyle !== "none" && parseFloat(cs.outlineWidth) > 0) || cs.boxShadow !== "none";
          return visible ? null : el.outerHTML.slice(0, 100);
        });
        if (r) missing.push(r);
      }
      expect(missing, missing.join("\n")).toEqual([]);
    });
  }

  test("skip link, reduced motion and the colour-blind palette", async ({ page }, info) => {
    test.skip(info.project.name === "mobile", "desktop");
    await page.emulateMedia({ reducedMotion: "reduce" });
    await page.goto("/pareto");
    await expect(page.getByTestId("auth-checking")).toHaveCount(0); // session check finished
    await expect(page.locator("#main")).toBeVisible();
    await page.keyboard.press("Tab");
    await expect(page.getByTestId("skip-link")).toBeFocused();
    await page.keyboard.press("Enter");
    await expect(page.locator("#main")).toBeFocused();
    // Reduced motion: trials appear at once instead of animating in.
    const study = await (await page.request.get(`${API}/demo/pareto`)).json();
    await expect(page.getByTestId("arrival-counter")).toHaveText(`Trial ${study.n_trials} of ${study.n_trials}`, { timeout: 3000 });
    // Palette toggle switches CSS tokens and persists.
    await loadDemo(page);
    await page.getByTestId("toggle-cvd").click();
    await expect(page.locator("html")).toHaveAttribute("data-palette", "cvd");
    const ok = await page.evaluate(() => getComputedStyle(document.documentElement).getPropertyValue("--color-ok").trim());
    expect(ok.toLowerCase()).toBe("#56b4e9");
    await shot(page, "replay-cvd", info.project.name);
    await page.reload();
    await expect(page.locator("html")).toHaveAttribute("data-palette", "cvd");
    await page.getByTestId("toggle-cvd").click();
    await expect(page.locator("html")).toHaveAttribute("data-palette", "standard");
  });
});
