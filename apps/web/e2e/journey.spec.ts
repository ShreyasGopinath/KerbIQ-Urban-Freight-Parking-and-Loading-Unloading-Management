/**
 * End-to-end journeys across every screen, using the real API and demo runs.
 * Desktop: one user path (replay → inspector → bay conversion → lab → compare →
 * report → pareto → demo → copilot → about). Mobile: every screen reachable
 * from the section menu and showing its loaded state.
 */
import { expect, test, type Page } from "@playwright/test";

const SCREENS: { label: string; path: string; ready: (p: Page) => Promise<void> }[] = [
  { label: "Policy Lab", path: "/lab", ready: (p) => expect(p.getByText("Presets")).toBeVisible() },
  { label: "Compare", path: "/compare", ready: (p) => expect(p.getByText("Difference, B − A")).toBeVisible({ timeout: 30_000 }) },
  { label: "Pareto", path: "/pareto", ready: (p) => expect(p.getByTestId("arrival-counter")).not.toHaveText("Trial 0 of 0", { timeout: 30_000 }) },
  { label: "Report", path: "/report", ready: (p) => expect(p.getByTestId("impact-net_benefit")).toBeVisible({ timeout: 30_000 }) },
  { label: "Demo", path: "/demo", ready: (p) => expect(p.getByTestId("demo-play")).toBeVisible() },
  { label: "About", path: "/about", ready: (p) => expect(p.getByTestId("licences")).toContainText("maplibre-gl") },
  { label: "Replay", path: "/", ready: (p) => expect(p.getByRole("button", { name: "Load demo bundle" }).or(p.getByTestId("day-strip"))).toBeVisible() },
];

test("desktop journey through every screen", async ({ page }, info) => {
  test.skip(info.project.name !== "desktop", "full journey on desktop; mobile covered below");
  test.setTimeout(180_000);
  // Replay: load demo, inspect the busiest bay, convert it.
  await page.goto("/");
  await page.getByRole("button", { name: "Load demo bundle" }).click();
  await expect(page.getByTestId("day-strip")).toBeVisible({ timeout: 30_000 });
  await page.locator('[data-testid="busiest-bays"] button').first().click();
  await expect(page.getByTestId("kerb-inspector")).toContainText("simulated days");
  await page.getByTestId("convert-no-stopping").click();
  // Lab: the draft carries the bay change.
  await expect(page).toHaveURL(/\/lab$/);
  await expect(page.getByTestId("bay-overrides")).toContainText("No-stopping kerb");
  // Compare → Report via its link.
  await page.getByRole("link", { name: "Compare" }).click();
  await expect(page.getByText("Difference, B − A")).toBeVisible({ timeout: 30_000 });
  await page.getByTestId("open-report").click();
  await expect(page.getByTestId("impact-dp")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByTestId("limitations")).toBeVisible();
  // Pareto.
  await page.getByRole("link", { name: "Pareto" }).click();
  await expect(page.getByTestId("arrival-counter")).not.toHaveText("Trial 0 of 0", { timeout: 30_000 });
  // Demo: start, see the first caption, exit.
  await page.getByRole("link", { name: "Demo" }).click();
  await page.getByTestId("demo-play").click();
  await expect(page.getByTestId("demo-overlay")).toHaveAttribute("data-step", "chaos", { timeout: 20_000 });
  await expect(page).toHaveURL(/localhost:3000\/$/);
  await expect(page.getByTestId("day-strip")).toBeVisible({ timeout: 30_000 });
  await page.keyboard.press("Escape");
  await expect(page.getByTestId("demo-overlay")).toHaveCount(0);
  // Copilot opens on any screen and reports its mode.
  // Next 16 keeps visited routes mounted but hidden: target the visible top bar.
  await page.locator('[data-testid="copilot-toggle"]:visible').click();
  await expect(page.getByTestId("copilot-dock")).toBeVisible();
  await expect(page.getByTestId("copilot-dock")).toContainText(/Live ·|Recorded answers only|Connecting/);
  await page.keyboard.press("Escape");
  // About: attribution and licences.
  await page.locator('a[href="/about"]:visible').first().click();
  await expect(page.getByTestId("attribution")).toContainText("OpenStreetMap contributors");
  await expect(page.getByTestId("licences")).toContainText("maplibre-gl");
  await page.screenshot({ path: "e2e/screenshots/about-desktop.png" });
});

test("mobile: every screen reachable from the section menu", async ({ page }, info) => {
  test.skip(info.project.name !== "mobile", "mobile navigation");
  test.setTimeout(180_000);
  await page.goto("/about");
  await expect(page.getByTestId("attribution")).toBeVisible();
  await page.screenshot({ path: "e2e/screenshots/about-mobile.png" });
  for (const s of SCREENS) {
    await page.getByRole("combobox", { name: /section/i }).selectOption({ label: s.label });
    await expect(page).toHaveURL(new RegExp(`${s.path === "/" ? "/$" : s.path}`));
    await s.ready(page);
  }
});
