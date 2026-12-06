# KerbIQ — UI Spec

> RECONSTRUCTION: the original project guide was not available. Section 8 below is
> reconstructed from the Phase 5b brief (2026-12-01). Replace it with the original
> text when available.

## 8. Animated replay (signature experience)
1. Trajectories decoded in a Web Worker into typed arrays; deck.gl TripsLayer with trail length, class colours and width; amber marker for cruising; pulsing red ripple for active double-parking; bay occupancy colours update at the playhead.
2. Timeline dock: play/pause, speed 1x–600x with smooth ramp, scrubber with heat-strips of blockage and occupancy from the timeseries, keyboard shortcuts (Space, arrows, +/−).
3. Animated KPI cards (spring count-ups) reading the timeseries at the playhead, with a sparkline of the day and a current-time marker.
4. Day/night tint tied to the simulated clock.
5. Ambient background-traffic particles along edges scaled by flow; Low-power toggle reducing particles and trail length.
6. Performance: memoised layers, updateTriggers, no React state at 60 fps; report FPS with 3,000 active trajectories.
Acceptance: Playwright plays 30 simulated minutes (playhead advances, no console errors); screenshots at the baseline peak hour show double-parking ripples and congested links, or report their absence.

## 9. Policy Lab, Compare, Pareto Explorer (reconstructed from the 2026-12-02 brief)
1. Policy Lab: preset gallery from scenarios/*.yaml; builder with controls generated from the scenario JSON schema (zod validation, inline messages); Run posts to /runs with a WebSocket progress ring; run history cards (seed, config hash); unsaved edits guarded on navigation.
2. Compare: two runs, split-screen replay with shared camera and one clock; delta KPI cards with confidence intervals for multi-seed batches; cost-of-inaction counter in INR (formula in tooltip); waterfall of component contributions for composite scenarios from precomputed ablations.
3. Pareto Explorer: delay vs CO₂e scatter (size revenue, colour equity) animating trial arrival in study order; brushing filters; parallel coordinates; a selected point loads into the Policy Lab and offers "Replay this policy".
Acceptance: Pareto point → replay in under 3 clicks; screenshots of each screen.

## 10. Kerb Inspector, Impact Report, Demo Mode, accessibility (2026-12-03 brief)
- **Kerb Inspector**: right drawer (bottom sheet on mobile), `role=dialog`; opens from a bay click or the Layers "busiest bays" list; Esc/close return focus to the opener; hides the Results panel while open. Content: stats (stops, revenue, illegal minutes on the link), seed-1 occupancy timeline, class donut, seed × hour heatmap, convert actions → Policy Lab draft.
- **Impact Report** `/report?a=&b=`: headline effects with 95% CI and p, programme costs, scenario cards (seeds, params/scenario hashes, code version), method, limitations (VALIDATION.md), assumptions (ASSUMPTIONS.md). Download PDF = browser print with A4 stylesheet.
- **Demo Mode** `/demo` (`?autostart=1`): steps from `public/demo/script.json`; captions templated from data (unresolved → "n/a"); Copilot step labelled "coming in Phase 7", no generated answer; Esc exit, Space pause, ←/→ step; offline via demo bundle + local tiles, with an "Offline basemap" pill.
- **Accessibility**: skip link; visible focus on all controls incl. map canvas; reduced motion (no camera easing, no pulses, instant Pareto arrival); colour-blind palette switch (Okabe–Ito status colours, persisted, applied to CSS tokens and deck.gl layers).

## 11. Policy Copilot dock (Phase 7)
- "Copilot" button in every top bar; right drawer (28rem) on desktop, full-screen sheet on phones; `role=dialog`, Esc closes, focus to input (live) or heading, returned to the button on close.
- Modes: **Live · model id** (streams steps: validating, running N seeds, comparing; then the verified answer) and **Recorded answers only (not live)** (input disabled; suggested prompts replay real recordings, each labelled "Recorded response, not live (model, date)").
- Answer: markdown Headline / Findings / Trade-offs / Caveats; footnote markers [n] with a "Sources" list of tool fields; amber note when the automatic (templated) summary replaced the model's text; refusals boxed in amber.
- Proposal card: validated scenario summary, **Run N seeds** (loads the replay) and **Open in Lab**.
- States: connecting, empty with suggested prompts, no recordings (how to record), streaming, errors (API unreachable, 429, provider failure).
