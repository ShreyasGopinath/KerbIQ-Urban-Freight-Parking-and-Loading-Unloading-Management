# KerbIQ: project memory for Claude Code

## What this project is
KerbIQ is a digital twin and policy lab for urban freight kerb management (parking and loading/unloading) in a dense Indian commercial district (default: Commercial Street, Shivajinagar, Bengaluru). A Python mesoscopic agent-based simulation models delivery vehicles, parking choice, lane blockage, congestion, emissions and policies. A FastAPI service exposes it. A Next.js web app visualises and compares scenarios with animated replay, an optimiser (Optuna NSGA-II) finds Pareto-optimal policies, and an AI Copilot (Anthropic API) translates natural-language what-ifs into validated scenarios and narrates results.
Audience: academic supervisors and industry professionals. Quality bar: scientifically defensible, visually exceptional.

## Repo layout
- services/sim/kerbiq/{data,model,policies,engine,optimise,copilot,api}
- services/sim/tests
- apps/web (Next.js, TypeScript, Tailwind, shadcn/ui, MapLibre, deck.gl)
- config/params.yaml (ALL model parameters with source comments)
- scenarios/*.yaml (scenario definitions)
- data/raw (git-ignored), data/processed, runs/ (git-ignored)
- docs/{PROGRESS.md,DECISIONS.md,ASSUMPTIONS.md,parameters.md,VALIDATION.md}

## Commands (keep these working)
- make setup: install Python (uv sync) and web (pnpm install) dependencies
- make check: ruff, mypy, pytest, web typecheck and lint. MUST pass before any commit
- make test: pytest with coverage
- make dev: run API on :8000 and web on :3000
- make data: build network, kerb inventory and demand
- make sim SCENARIO=scenarios/baseline.yaml SEEDS=20: run batch
- make optimise: run the Optuna study

## Hard rules
1. Determinism: every simulation takes an explicit seed; same seed + same config = identical output. Use numpy Generator objects, never global random state.
2. No magic numbers: every model parameter lives in config/params.yaml with a comment naming its source or marking it ASSUMPTION. Mirror new parameters in docs/parameters.md.
3. Never invent results. Numbers shown in the UI, reports or Copilot text must come from simulation output files. Never hard-code fake data to make the UI look good; use clearly labelled sample data only in tests.
4. Type everything: Python type hints (mypy clean), TypeScript strict mode, Pydantic models for all API payloads, generated or shared types for the frontend.
5. Tests: every new module gets unit tests. Model changes need a regression test. Include conservation tests (bay occupancy <= capacity, no vehicle in two places, time monotonic).
6. Secrets: never print, log or commit API keys. Read ANTHROPIC_API_KEY from environment only. .env is git-ignored.
7. Keep files focused: aim for under 400 lines per file; split when larger.
8. Performance targets: one 12-hour baseline simulation under 60 seconds on a laptop; trajectory payload for the UI under 15 MB (use compact arrays, not verbose JSON).
9. Do not add dependencies without stating why in DECISIONS.md.
10. Do not change model equations or default parameters without recording the reason in DECISIONS.md.

## Domain glossary
Kerb = curb. Bay = a managed kerb segment with capacity, allowed vehicle classes, schedule and price. Dwell = time a vehicle occupies a bay. Double-parking = stopping in the live lane, reducing link capacity. Blockage factor = fraction of lane capacity lost on an edge. Flex zone = bay whose use changes by time of day. Vehicle classes: handcart, goods3w (goods three-wheeler), lcv (light commercial vehicle, e.g. Tata Ace), mcv (medium truck), cargobike.

## Frontend design rules
- Theme: dark 'mission control' look; accent cyan/teal for flow, amber for stress, red for blockage, green for compliant. Contrast must meet WCAG AA.
- Use framer-motion for panel transitions and number count-ups, deck.gl TripsLayer for vehicle trails, MapLibre fill-extrusion for 3D buildings.
- Every chart has titles, units, and tooltips. Every screen has loading, empty and error states.
- Keep 60 fps: memoise layers, avoid re-creating deck.gl layer data per frame.
- Take Playwright screenshots (desktop 1440x900 and mobile 390x844) after UI work and review them before declaring done.

## Workflow expectations
- Before coding a non-trivial task: restate the goal, list files you will touch, propose a plan, wait for approval.
- After coding: run make check, summarise what changed, list anything uncertain or assumed, update docs/PROGRESS.md and docs/DECISIONS.md, then propose a git commit message.
- If a requirement is ambiguous or a design decision affects scientific validity, ask me instead of guessing.
- Prefer simple, readable code over clever code. Add docstrings explaining the modelling meaning of functions, not only the mechanics.

## Current status
See docs/PROGRESS.md (update at the end of every task).