/**
 * Copilot dock: live streaming (mocked API), offline recorded replay and the
 * empty "no recordings" state. All responses here are TEST SAMPLE DATA routed
 * by Playwright, never shown in the real app.
 */
import { expect, test, type Page } from "@playwright/test";

const SHOTS = "e2e/screenshots";
const SAMPLE_EVENTS = [
  { type: "status", text: "Thinking…" },
  { type: "tool", name: "propose_scenario", status: "started" },
  { type: "proposal", ok: true, proposal_id: "p1", summary: ["P1 StaticZones: 30 dedicated loading bays (rule=illegal_first)"], scenario: { name: "more_bays", policies: [{ type: "static_zones", params: { n_bays: 30, selection_rule: "illegal_first" } }] } },
  { type: "tool", name: "propose_scenario", status: "done" },
  { type: "tool", name: "compare_runs", status: "started" },
  { type: "tool", name: "compare_runs", status: "done" },
  { type: "final", kind: "answer", verified: true, text: "## Headline\nTEST SAMPLE: double-parking falls by 49.8[^1] veh-min/day.\n\n## Findings\n- Sample finding.", footnotes: [{ id: "1", source: "1:compare_runs.kpis.dp_minutes_total.diff" }] },
];

async function mockLive(page: Page) {
  await page.route("**/copilot/status", (r) => r.fulfill({ json: { available: true, model: "test-sample-model", provider: "example.test", run_seeds: 5 } }));
  await page.route("**/copilot/chat", (r) => r.fulfill({ contentType: "text/event-stream", body: SAMPLE_EVENTS.map((e) => `data: ${JSON.stringify(e)}\n\n`).join("") }));
}

test("live: streams steps, proposal card with Run, footnoted verified answer; Esc returns focus", async ({ page }, info) => {
  await mockLive(page);
  await page.goto("/lab");
  const toggle = page.getByTestId("copilot-toggle");
  await toggle.click();
  const dock = page.getByTestId("copilot-dock");
  await expect(dock).toBeVisible();
  await expect(dock).toContainText("Live · test-sample-model");
  await expect(page.getByTestId("copilot-input")).toBeFocused();
  await page.getByTestId("copilot-input").fill("What if we add 30 loading bays where illegal parking is worst?");
  await page.keyboard.press("Enter");
  const answer = page.getByTestId("copilot-answer").last();
  await expect(answer).toHaveAttribute("data-kind", "answer");
  await expect(answer.getByTestId("copilot-proposal")).toContainText("30 dedicated loading bays");
  await expect(answer.getByTestId("copilot-run")).toBeEnabled();
  await expect(answer.getByTestId("copilot-run")).toContainText("Run 5 seeds");
  await expect(answer.locator("sup")).toHaveText("[1]");
  await expect(answer.getByTestId("copilot-sources")).toContainText("1");
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${SHOTS}/copilot-live-${info.project.name}.png` });
  await page.keyboard.press("Escape");
  await expect(dock).toHaveCount(0);
  await expect(toggle).toBeFocused();
});

test("offline: recorded answers are replayed and labelled as recordings", async ({ page }, info) => {
  await page.route("**/copilot/status", (r) => r.abort("connectionrefused"));
  await page.route("**/copilot-recordings/index.json", (r) => r.fulfill({ json: { recordings: [{ id: "compare-combined", question: "q", model: "test-sample-model", recorded_at: "2026-12-04T10:00:00+00:00" }] } }));
  await page.route("**/copilot-recordings/compare-combined.json", (r) => r.fulfill({ json: { id: "compare-combined", question: "How does the combined package compare with the baseline?", model: "test-sample-model", provider: "example.test", recorded_at: "2026-12-04T10:00:00+00:00", events: SAMPLE_EVENTS } }));
  await page.goto("/report");
  await page.getByTestId("copilot-toggle").click();
  await expect(page.getByTestId("copilot-mode-recorded")).toBeVisible();
  await expect(page.getByTestId("copilot-input")).toBeDisabled();
  await expect(page.getByTestId("copilot-suggest-optimiser")).toBeDisabled();
  await page.getByTestId("copilot-suggest-compare-combined").click();
  await expect(page.getByTestId("copilot-recorded-label").first()).toContainText("Recorded response, not live (test-sample-model");
  await expect(page.getByTestId("copilot-answer").last()).toHaveAttribute("data-kind", "answer");
  await expect(page.getByTestId("copilot-run")).toBeDisabled();
  await page.waitForTimeout(400);
  await page.screenshot({ path: `${SHOTS}/copilot-recorded-${info.project.name}.png` });
});

test("offline with no recordings explains how to record", async ({ page }, info) => {
  test.skip(info.project.name === "mobile", "same state on both layouts");
  await page.route("**/copilot/status", (r) => r.abort("connectionrefused"));
  await page.route("**/copilot-recordings/**", (r) => r.fulfill({ status: 404, body: "" }));
  await page.goto("/pareto");
  await page.getByTestId("copilot-toggle").click();
  await expect(page.getByTestId("copilot-empty")).toContainText("No recorded answers yet");
  await expect(page.getByTestId("copilot-suggest-compare-combined")).toBeDisabled();
});
