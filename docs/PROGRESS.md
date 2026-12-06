# KerbIQ — Progress

| Phase | Status | Notes |
|-------|--------|-------|
| 0 — Project skeleton | ✅ Done | Folder structure, toolchain, Makefile, config templates |
| 0.5 — Parameter research & field survey kit | ✅ Done | params.yaml populated, Pydantic SimParams, field survey template |
| 1 — Network & kerb data | ✅ Done | OSMnx network, bay inventory, GeoJSON cache; `make data` wired |
| 2 — Demand model | ✅ Done | Poisson day generator, deliveries.parquet, preview map |
| 3 — Simulation engine | ✅ Done | Event-driven mesoscopic engine, P0 baseline, KPIs, outputs, diagnostics |
| 4 — FastAPI service | ✅ Done | REST endpoints, SQLite index, WebSocket replay, OpenAPI TS types |
| 5 — Web visualisation | 🟡 5a done (awaiting review) | App shell, design tokens, 3D MapLibre + deck.gl map (roads by speed ratio, kerb bays by occupancy, POIs by demand), timeline scrubber/playback, KPI panel, loading/empty/error states, Playwright smoke + screenshots, 60 fps measured. Next: vehicle trails (TripsLayer), scenario comparison |
| 6 — Optimiser | ✅ Done | Optuna NSGA-II study, Pareto front export, precomputed demo |
| 7 — AI Copilot | ✅ Done (live model test pending a key) | Open-weight model via OpenAI-compatible provider; tools, guardrails, numeric verifier, brief, dock |
| 8 — Validation | ✅ Done | Optuna calibration, OAT+LHS sensitivity, 20-seed batch, 4 figures, VALIDATION.md |

## Phase 5a notes (2026-12-01)
- Backend: `bay_id` now logged on park events; per-edge speed ratios recorded; new typed endpoints; demo runs regenerated (`make demo`), KPIs identical to before.
- Frontend: `make types` regenerates `apps/web/lib/api-types.ts`. Smoke tests: `pnpm -C apps/web test:e2e`; FPS: `PERF=1 pnpm -C apps/web exec playwright test --project=perf`.
- Fixed (2026-12-01): kerb inventory junction/double-count bug (1,552 → 7,612 bays, 112 → 838 edges) and the per-bay MNL IIA artefact (legal = best available bay). Recalibrated (illegal share 0.346 vs 0.35 target, 20.48 km/h vs 20), VALIDATION.md, figures, demo runs and Pareto front (52 policies) regenerated.
- UI: stopped-vehicles layer (legal/footpath/double at the playhead), study-area circle, observed speed range in legend, colour markers on KPIs, compact mobile results grid, de-duplicated attribution. FPS 56–60 with all layers. Smoke tests use hardware WebGL (~13 s each).
- Still open: capacity-driven policies (flex zones, dynamic pricing) have no effect because occupancy never binds at current demand; road speed ratios stay ≥ 0.98 (BPR at low v/c).

## Audit fixes (2026-12-01, round 3)
- Model/KPIs: simulated day extended to 06–22 (covers demand window); KPIs use realised parked time; bay capacity = largest single-class capacity, legal bays only; constants moved to params.yaml. Recalibrated (0.343 / 20.46 km/h), VALIDATION.md, figures, demo runs and Pareto front (56 policies) regenerated.
- API: scenario-name validation (path traversal), validated-GeoJSON cache, `n_vehicles_in_window` KPI.
- Web: React-hooks/a11y lint enabled (fixed ref-in-render, stale callback, slider ARIA); dock full-width below 1280 px, adaptive ticks, attribution placed per breakpoint, preset re-click re-frames; "Deliveries completed of N in window".
- Tests: 106 Python; Playwright 9 (incl. Run-button flow and overlap checks at 5 viewport sizes). FPS 60 (p95 18.6 ms).
- Still open: dynamic pricing / flex zones inert at current demand (area-wide occupancy < 0.1%); road speeds ≥ 0.98; choice parameters weakly identified without field counts.

## Phase 5b — Animated replay (2026-12-01)
- Done: worker-decoded trajectories + TripsLayer (class colour/width), vehicle heads, double-parking ripples, searching halos, background traffic (Little's law), day/night basemap tint, speed 1–600× with ramp + shortcuts, heat-strips, KPI cards with springs + sparklines, low-power mode.
- Tests: 6 unit (decoder, traffic, searches, sun), replay acceptance (30 sim-min playback, peak-hour ripples), all smoke/overlap tests pass. FPS 60 with 3,000 active trajectories (stress fixture).
- Data findings: no congested links (min speed ratio 0.988); no searching in demo runs; peak 4 moving vehicles.
- Left: /ui-review pass on mobile with new KPI cards and dock; Layers panel is long (consider collapsible sections).

## Phase 5c — Policy Lab, Compare, Pareto Explorer (2026-12-02)
- Done: `/lab`, `/compare`, `/pareto` with section nav; schema-driven builder (zod), seeds 1/5/20, WebSocket progress ring, run history with params + scenario hashes; split-screen replay with shared camera/clock; paired 20-seed delta cards; cost-of-inaction counter; Shapley waterfall; Pareto scatter + parallel coordinates with brushing, trial-order animation, Replay (2 clicks) / Open in Lab.
- Backend: typed policy schemas, `/scenarios/{name}`, `/runs/{id}/summary`, `/compare`, `/economics`, `/demo/pareto`, `/demo/ablation`, seed progress over WS, per-bin economics in timeseries, revenue per optimiser trial; `make demo-full`.
- Tests: 116 Python, 29 Playwright (incl. 7 new flow tests; Pareto → replay asserted at 2 clicks).
- Findings: in combined_example, enforcement contributes −38.6 of −49.8 veh-min double-parking and off-peak +14.8 of +17.4 pp compliance; dynamic pricing contributes 0. Cost of inaction (baseline vs combined) ends near −₹6,500 because the baseline issues more fines.

## Phase 5d — Kerb Inspector, Impact Report, Demo Mode, accessibility (2026-12-03)
- Kerb Inspector drawer (map click or "busiest bays" list): occupancy timeline, class donut, illegal minutes on the bay's link, revenue, seed × hour heatmap, "What if I convert this bay?" → Policy Lab draft via scenario `bay_overrides`.
- Impact Report (/report): net city benefit, vehicle-hours, CO2e, equity, double-parking, compliance with paired 95% CIs; programme costs; scenario cards with seeds, params/scenario hashes; limitations (VALIDATION.md) and assumptions (ASSUMPTIONS.md); A4 print stylesheet + Download PDF (browser print).
- Demo Mode (/demo, public/demo/script.json): 6 scripted steps, captions resolved from API/bundle data; Copilot step is a labelled placeholder (no AI answer). Esc/Space/←/→. Works offline from `make offline` (demo-bundle JSON + local z12–15 tiles).
- Accessibility: skip link, visible focus rings (incl. map canvas), focus return from drawer, reduced-motion paths, colour-blind palette toggle (Okabe–Ito, validated) for CSS and deck.gl layers.
- Engine: revenue now uses the price paid at park start (was end-of-day bay price; changes dynamic-pricing revenue). Programme costs moved to params.yaml.
- Checks: make check passes (122 pytest). Playwright: 43 pass, 20 skipped by project.
- Docs: DATA_SCHEMA, UI_SPEC §10, ASSUMPTIONS 16–17 updated. Full Playwright suite: 43 passed, 0 flaky (2 workers, 1 retry allowed).

## Phase 7 — AI Policy Copilot (2026-12-04)
- Backend `kerbiq/copilot/` (llm, guard, verify, tools, narrative, agent) + `api/routes_copilot.py`: `/copilot/status`, `/copilot/chat` (SSE), `/copilot/brief`.
- Five read-only tools; Pydantic validation with one repair then clarification; deterministic scope and secret screens; numeric verifier with footnotes, one regeneration, templated fallback; per-IP rate limit; no prompt logging; key from env only.
- Web: Copilot dock (live streaming, proposal cards with Run / Open in Lab, sources, recorded replay mode, all states).
- Tests: 16 scripted questions + unit/API tests (31 pytest), Playwright `copilot.spec.ts`.
- Scripts: `record_copilot.py` (real transcripts for offline), `eval_copilot_models.py` (compare models). Manual plan: docs/COPILOT_TEST_PLAN.md.
- Open: choose the model (needs the key in `.env`), record offline answers.

## Phase 8 — Testing, performance, packaging, documentation (2026-12-06)
- Coverage: engine + policies 96% (gate 85% in `make test`); `engine/run.py` 35% → 99%; 161 pytest.
- E2E: journey spec (all screens, desktop path + mobile menu), warm-up global setup; full suite passes; smoke + journey pass against the Docker production build.
- Performance (docs/PERFORMANCE.md): 16 h day in ~1.0–1.2 s/seed; trajectories 268 KB (30 KB gz); 60 fps incl. 3,000-vehicle stress; bundle 0.94 MB gz.
- Packaging: Dockerfiles + docker-compose (runs volume, demo snapshot auto-unpack); `make demo-check` (45 checks).
- Docs: README, ARCHITECTURE, MODEL, API (generated), PERFORMANCE, LIMITATIONS, FUTURE_WORK; report skeleton + build script; About & licences page.
- Fixed: `httpx` was a dev-only dependency although the Copilot needs it at runtime (found by the Docker build).
- Open: project licence (author's choice), `docs/LITERATURE.md`, pandoc for the PDF, stale main table in parameters.md.

## Sign-in and deployment prep (2026-12-06)
- API-enforced single-account sign-in (scrypt + signed tokens), `/login` page, sign-out, session handling across REST, SSE, worker and WebSocket; `scripts/add_user.py`.
- Tests: 12 auth pytest; Playwright `auth.spec.ts` (redirect, wrong password, sign-in, data, Copilot, sign-out, open-redirect) on desktop + mobile against an auth-enabled API.
- Deployment: `docs/DEPLOY.md`, `deploy/hf-space/`, `scripts/deploy_hf_space.py`, CORS from `KERBIQ_CORS_ORIGINS`.
- Open: create the real account, choose public Space vs. other API host, deploy.
