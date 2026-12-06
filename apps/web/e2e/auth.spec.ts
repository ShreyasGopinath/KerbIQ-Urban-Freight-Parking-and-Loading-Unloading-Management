/**
 * Sign-in, against a real API with an account configured. Runs only when
 * E2E_AUTH_USER / E2E_AUTH_PASSWORD are set (test credentials for a throwaway
 * API instance); otherwise only the development-mode check runs.
 */
import { expect, test } from "@playwright/test";

const API = "http://localhost:8000";
const USER = process.env.E2E_AUTH_USER;
const PASS = process.env.E2E_AUTH_PASSWORD;

test("development mode: /login explains sign-in is off", async ({ page }) => {
  test.skip(!!USER, "server has sign-in enabled in this run");
  await page.goto("/login");
  await expect(page.getByTestId("login-disabled")).toBeVisible();
});

test.describe("with sign-in enabled", () => {
  test.skip(!USER || !PASS, "set E2E_AUTH_USER and E2E_AUTH_PASSWORD with an auth-enabled API");

  test("redirects, rejects a wrong password, signs in, loads data, signs out", async ({ page }, info) => {
    test.setTimeout(120_000);
    // Protected screen → login with a return path.
    await page.goto("/compare");
    await expect(page).toHaveURL(/\/login\?next=%2Fcompare/);
    await expect(page.getByTestId("login-user")).toBeFocused();
    await page.screenshot({ path: `e2e/screenshots/login-${info.project.name}.png` });

    // Wrong password: generic message, password cleared, still on /login.
    await page.getByTestId("login-user").fill(USER!);
    await page.getByTestId("login-password").fill("definitely-not-the-password");
    await page.getByTestId("login-submit").click();
    await expect(page.getByTestId("login-error")).toHaveText("Invalid username or password.");
    await expect(page.getByTestId("login-password")).toHaveValue("");

    // Correct password: back to Compare with real data (requests carry the token).
    await page.getByTestId("login-password").fill(PASS!);
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/compare/);
    await expect(page.getByText("Difference, B − A")).toBeVisible({ timeout: 30_000 });

    // Reload keeps the session (tab-scoped storage).
    await page.reload();
    await expect(page.getByText("Difference, B − A")).toBeVisible({ timeout: 30_000 });

    // Replay: trajectories come through the worker with the token.
    await page.goto("/");
    await page.getByRole("button", { name: "Load demo bundle" }).click();
    await expect(page.getByTestId("day-strip")).toBeVisible({ timeout: 30_000 });

    // Copilot status is authorised (live or recorded, but never a sign-in error).
    await page.locator('[data-testid="copilot-toggle"]:visible').click();
    await expect(page.getByTestId("copilot-dock")).toContainText(/Live ·|Recorded answers only/);
    await page.keyboard.press("Escape");

    // Sign out → login; the API refuses requests without a token.
    await page.locator('[data-testid="sign-out"]:visible').click();
    await expect(page).toHaveURL(/\/login/);
    expect((await page.request.get(`${API}/runs`)).status()).toBe(401);
    await page.goto("/pareto");
    await expect(page).toHaveURL(/\/login\?next=%2Fpareto/);
  });

  test("open redirect is refused", async ({ page }) => {
    await page.goto("/login?next=//evil.example/x");
    await page.getByTestId("login-user").fill(USER!);
    await page.getByTestId("login-password").fill(PASS!);
    await page.getByTestId("login-submit").click();
    await expect(page).toHaveURL(/localhost:3000\/$/);
  });
});
