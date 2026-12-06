import { defineConfig, devices } from "@playwright/test";

/**
 * Smoke + screenshot suite. Starts the FastAPI service and the Next dev
 * server (or reuses running ones from `make dev`).
 * Mobile runs in Chromium with iPhone-class metrics (390×844), not WebKit.
 */
export default defineConfig({
  testDir: "./e2e",
  globalSetup: "./e2e/global-setup.ts",
  timeout: 90_000,
  // The dev server compiles routes on first hit and tests run real simulations;
  // more parallel workers than this starve both and cause timeouts.
  workers: 2,
  // One retry for load-induced timeouts; retried passes are reported as "flaky", not hidden.
  retries: 1,
  expect: { timeout: 20_000 },
  reporter: [["list"]],
  use: {
    baseURL: "http://localhost:3000",
    trace: "retain-on-failure",
    // Hardware WebGL in headless Chromium (Metal on macOS); otherwise it falls
    // back to SwiftShader, which is ~3x slower with thousands of kerb bays.
    launchOptions: { args: ["--use-angle=metal", "--ignore-gpu-blocklist", "--enable-gpu"] },
  },
  webServer: [
    {
      command: "cd ../../services/sim && .venv/bin/uvicorn kerbiq.api:app --port 8000",
      url: "http://localhost:8000/health",
      reuseExistingServer: !process.env.CI,
      timeout: 60_000,
    },
    {
      command: "pnpm dev",
      url: "http://localhost:3000",
      reuseExistingServer: !process.env.CI,
      timeout: 120_000,
    },
  ],
  projects: [
    // Pure-function unit tests (Node only, no browser or servers needed).
    { name: "unit", testMatch: /unit\/.*\.spec\.ts/ },
    {
      name: "desktop",
      testIgnore: [/perf\.spec/, /unit\//],
      use: { ...devices["Desktop Chrome"], viewport: { width: 1440, height: 900 } },
    },
    {
      name: "mobile",
      testIgnore: [/perf\.spec/, /unit\//],
      use: {
        ...devices["Desktop Chrome"],
        viewport: { width: 390, height: 844 },
        deviceScaleFactor: 3,
        isMobile: true,
        hasTouch: true,
      },
    },
    // Frame-rate measurement needs a real GPU: headed Chromium, opt-in with PERF=1.
    ...(process.env.PERF
      ? [
          {
            name: "perf",
            testMatch: /perf\.spec/,
            use: {
              viewport: { width: 1440, height: 900 },
              headless: false,
              launchOptions: { args: ["--ignore-gpu-blocklist", "--enable-gpu-rasterization"] },
            },
          },
        ]
      : []),
  ],
});
