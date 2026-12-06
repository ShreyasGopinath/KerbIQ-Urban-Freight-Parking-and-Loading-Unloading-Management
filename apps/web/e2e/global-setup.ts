/**
 * Warm-up: the Next dev server compiles each route on first request, which
 * took 10–60 s under parallel tests and caused the load-only timeouts. Compile
 * every screen once before any test starts. No-op cost on a production build.
 */
const ROUTES = ["/", "/lab", "/compare", "/pareto", "/report", "/demo", "/about"];

export default async function globalSetup(): Promise<void> {
  const base = process.env.PLAYWRIGHT_BASE_URL ?? "http://localhost:3000";
  for (const r of ROUTES) {
    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        const res = await fetch(base + r, { signal: AbortSignal.timeout(120_000) });
        if (res.ok) break;
      } catch {
        await new Promise((ok) => setTimeout(ok, 2000));
      }
    }
  }
}
