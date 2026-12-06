# Performance

Measured on 2026-12-06 on an Apple M1 (8 cores), with Python 3.12.16, Chromium (ANGLE Metal),
the calibrated parameters and the demo data. Targets come from CLAUDE.md.

## Summary

| Target (CLAUDE.md) | Result | Status |
|---|---|---|
| One 12-hour baseline simulation < 60 s on a laptop | **1.0–1.1 s** per seed for a full **16-hour** day (06:00–22:00) | Met (≈ 55× headroom) |
| Trajectory payload for the UI < 15 MB | **268 KB** raw JSON, **30 KB** gzipped (baseline, 328 vehicles) | Met |
| 60 fps (keep layers memoised) | **60 fps** mean, p95 17.6 ms, 0 frames > 33 ms (1440×900, real run) | Met |

## Simulation
Script: `PYTHONPATH=services/sim python <profile script>` running `engine.run.run_one`, three seeds per scenario.

| Scenario | Wall time per seed (s) | Vehicles |
|---|---|---|
| baseline | 1.13, 0.98, 1.00 | 328 |
| combined_example | 1.23, 1.23, 1.23 | 328 |

- Peak resident memory: 344 MB (one process).
- cProfile, baseline seed 1, 1.9 s total including loading inputs:

| Function | Cumulative time |
|---|---|
| `engine.run` event loop | 1.51 s |
| `routing.shortest_path` | 0.64 s (2,877 calls) |
| `choice._candidate_bays` | 0.34 s (scans bay coordinates within the walk radius) |
| `edge_speeds._sample` | 0.32 s (output-only replay sampling) |
| `congestion.bpr_travel_time` | 0.26 s (202 k calls) |

- **Batch scale.** The full demo (`make demo-full`) took 1,196 s on 2 workers:
  - 6 replays;
  - 120 batch runs;
  - an 80-trial × 3-seed NSGA-II study (762 s);
  - 53 Pareto replays;
  - a 16-subset × 20-seed ablation (226 s).
- **Headroom if demand grows.** Shortest-path routing and the bay scan dominate. A spatial
  index for bays and cached routes are the first optimisations to make.

## API (Docker image, warm and cold, localhost)

| Endpoint | Raw | Gzipped | Time |
|---|---|---|---|
| `/runs/demo_baseline/trajectories` | 268 KB | 30 KB | 16 ms |
| `/runs/demo_baseline/edge-speeds` | 3.6 MB | 47 KB | 0.39–0.47 s |
| `/kerb` (7,612 bays) | 3.6 MB | 248 KB | 17 ms |
| `/network` | 434 KB | 45 KB | 5 ms |
| `/demo/pareto` | 205 KB | 23 KB | 0.12 s warm / 0.31 s cold |
| `/runs/demo_batch_baseline/bays/{id}/profile` (20 seeds) | n/a | n/a | 0.10 s warm / 0.16 s cold |
| `/impact`, `/compare` (20 seeds, paired) | 3 KB | n/a | 10–30 ms |

`GET /runs` stayed under 20 ms while a new simulation ran in the process pool.

## Web app
- **Production bundle** (`next build`, standalone): 38 JS/CSS files, **3.27 MB raw / 0.94 MB gzipped**.
  - The largest chunk is the map stack (MapLibre + deck.gl): 1.6 MB raw / 431 KB gzipped.
  - All 8 routes are prerendered.
- **Frame rate** (`PERF=1 pnpm exec playwright test --project=perf`, headed Chromium with a GPU,
  results in `apps/web/e2e/screenshots/perf*.json`):

| Scene | Mean fps | p95 frame | p99 frame | > 33 ms |
|---|---|---|---|---|
| Idle, playing | 60 | 17.5 ms | 17.7 ms | 0 |
| Pan/zoom, paused | 60 | 17.6 ms | 17.8 ms | 0 |
| Pan/zoom, playing | 60 | 17.6 ms | 17.7 ms | 0 |
| Basemap only | 59.8 | 17.6 ms | 17.7 ms | 0 |
| Stress: 3,000 simultaneous vehicles (test-only fixture), playing | 60 | 17.7 ms | 17.8 ms | 0 |
| Stress, pan/zoom | 60 | 17.7 ms | 17.8 ms | 0 |
| Stress, low-power mode | 60 | 17.7 ms | 17.7 ms | 0 |

## Packaging
- Docker images:
  - API: 1.43 GB (Python 3.12 slim with the geospatial stack);
  - web: 417 MB (Node 22 slim, standalone server).
- Cold `docker compose up --build`:
  - API build: 46 s;
  - web build: 43 s;
  - start until healthy: about 10 s, which includes unpacking the 9.7 MB demo snapshot.

## Deviations and notes
- **No deviation from the targets.** The simulation target names 12 hours; KerbIQ simulates
  16 hours and is still about 55 times faster than required.
- **Frame-rate numbers need a GPU.** In CI or headless software rendering (SwiftShader), frame
  rates are about 3 times lower; that's why the performance project is opt-in.
- **Load-only test timeouts.** Before the warm-up step (`e2e/global-setup.ts`), some end-to-end
  tests timed out only under parallel load. The cause was the dev server compiling routes on first
  hit, not the app.
  - One timeout was seen once on the very first request after a fresh Docker build, and did not recur.
  - It did not recur in two later Docker runs (no retries) or in a run that started a new
    simulation while timing `GET /runs`.
