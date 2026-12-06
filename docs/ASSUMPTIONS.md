# KerbIQ — Assumptions

Each assumption must be revisited during calibration. Mark as VALIDATED once empirical data is used.

1. **[OPEN]** Arrival rates by vehicle class are uniform over each hour of the simulation day. (Simplification — real arrivals likely have finer time-of-day patterns.)
2. **[OPEN]** Dwell times follow a lognormal distribution. (Common in parking literature; to be tested against field data.)
3. **[OPEN]** Drivers choose the nearest available bay with available capacity, weighted by a multinomial logit. (Rational-approximation; ignores information asymmetry.)
4. **[OPEN]** A double-parked vehicle reduces link capacity by a fixed blockage factor independent of road width. (Will be replaced with HCM lane-width function once road geometry is available.)
5. **[OPEN]** Vehicle emission factors are taken from ARAI/CPCB 2023 compendium and treated as constant (no cold-start, no gradient correction).
6. **[OPEN]** Driver value of time is homogeneous across the population. (Heterogeneous VoT to be added in Phase 6.)
7. **[OPEN]** The study area is Commercial Street, Shivajinagar, Bengaluru. OSM road network is assumed complete and accurate for this corridor.
8. **[OPEN]** Replay road colour uses the *speed ratio* free-flow time ÷ BPR travel time, sampled every `engine.edge_speed_sample_s` (60 s) and averaged per 5-min bin. The engine's per-edge EMA flow only updates when a vehicle exits the edge, so ratios on quiet edges are piecewise-constant (they keep the last estimate). Output-only; does not affect dynamics.
9. **[OPEN]** 3D building heights in the web map come from OpenMapTiles `render_height` (OSM `height` / `building:levels`, else a schema default). Visual context only; not used by the model.
10. **[RESOLVED 2026-12-01]** Kerb inventory junction bug: junctions are now nodes with ≥ 3 distinct neighbours; edges between junctions keep their middle (15 m clearance trimmed at each junction end); two-way edges own only their nearside (left) kerb, one-way edges both. Inventory: 1,552 → 7,612 bays (112 → 838 edges).
11. **[OPEN]** Parking choice treats legal parking as a single alternative: the highest-utility available bay within `walk_radius_m` (nested-logit limit, legal nest fully correlated). Drivers are assumed to identify the best free bay; search for it is represented by the cruise alternative.
12. **[OPEN]** Kerb side ownership follows left-hand traffic: on two-way streets vehicles stop at their nearside (left) kerb; one-way streets allow both kerbs.
13. **[OPEN]** Background (non-delivery) traffic 18:00–22:00 is 0.40 of base capacity, equal to the 14:00–18:00 bucket. No count data; TO VERIFY from BBMP counts.
14. **[OPEN]** Enforcement after 18:00: scenarios without patrol units apply the per-minute fine rate all day (06–22); `combined_example` patrols keep their default 07:00–18:00 shift, so it has no enforcement 18–22.
15. **[OPEN]** A bay holds at most its largest single-class capacity at once (class capacities are alternatives, not additive).
16. **[OPEN]** Programme costs (`economics.programme_costs`) are placeholder daily rates (static bay ₹200, flex bay ₹60, reservation system ₹1,000, micro-hub ₹8,000 at full share, enforcement ₹2,000 per unit intensity). TO VERIFY against BBMP/BTP cost data; they drive net city benefit.
17. **[OPEN]** The Kerb Inspector attributes illegal minutes to a bay via its street link: a double-parked or footpath stop counts for every bay on the link of the vehicle's delivery destination. The model does not tie illegal stops to a specific bay.
18. **[OPEN]** Copilot caps (`copilot.limits`): prices ≤ ₹200/h, fines ≤ ₹5,000, ≤ 200 bays per policy, enforcement intensity ≤ 5, ≤ 10 patrol units, fees ≤ ₹500. Chosen as a margin over the calibrated presets and optimiser ranges; values beyond are outside the tested model envelope.
19. **[OPEN]** Copilot scope list (weather, incidents, events, transit, other areas, powertrains) is a keyword screen; paraphrases it misses fall to the model, which is instructed to refuse the same topics.
