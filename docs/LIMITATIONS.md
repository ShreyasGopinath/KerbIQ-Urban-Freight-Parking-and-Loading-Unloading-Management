# Limitations

KerbIQ compares kerb policies on a simulated weekday. Treat its numbers as **relative evidence
between scenarios under stated assumptions**, not as forecasts for Commercial Street. The most
important limitations come first.

## Evidence and calibration
1. **No local field data.** There are no field counts or surveys yet (`field_counts.parquet` is
   absent). Calibration matched two aggregate literature targets: a 35% illegal-stop share and a
   20 km/h corridor speed. Dwell times, arrival profiles, kerb occupancy and travel times have not
   been checked against local observations ([VALIDATION.md](VALIDATION.md) §5).
2. **Weak identification.** Five choice parameters were fitted to two targets. `walk_time_coeff`
   sits near its search bound, and `walk_radius_m` has no effect at the calibrated point.
3. **Many parameters are assumptions.** These include programme costs, value of time,
   class-specific blockage factors, idling emissions, background-flow shares and the Copilot caps.
   They are flagged ASSUMPTION in `config/params.yaml`. Net city benefit in particular rests on
   placeholder programme costs, so its sign can change once real costs are used.
4. **No verified literature base in the repository.** The report's references chapter is a template
   until a verified literature list is added. Parameter source notes cite standard works
   (BPR/HCM, IPCC, ARAI), but those citations have not been checked here.

## Model scope
5. **Low demand against a large kerb supply.** The day has 328 deliveries against 4,580 legal bays,
   so area-wide bay occupancy stays under 0.1%. Capacity-driven policies therefore have little
   effect:
   - dynamic pricing falls to ₹0 at its first update;
   - flex zones match the baseline.
   Testing them properly needs higher or street-level demand.
6. **Generated kerb geometry.** Bays are 6 m segments with legal or no-stopping status assigned by
   hash at a 60% legal share, not surveyed regulations.
7. **Single synthetic depot.** All trips start at the network centroid, not at observed entry
   points or warehouses.
8. **Background traffic is not agent-based.** It enters only as a time-of-day share of capacity,
   so its route choice, signals and junction delays are not modelled. Delay is measured against a
   fixed reference speed.
9. **Not modelled at all:** pedestrians, footpath conflicts, cyclists and buses as agents; weather;
   incidents; events and festivals; other districts; electric or other powertrain choice; driver
   learning across days; and the time a delivery takes beyond dwell.
10. **Illegal parking is attributed by street link,** not by bay, in the Kerb Inspector.
11. **The Pareto front uses 3 seeds per trial,** so close-together points may not differ
    significantly. Compare chosen policies with 20-seed batches.

## Software
12. **The Copilot depends on a third-party model.**
    - The free-tier models used in testing take 30–110 s per request, and their catalogues
      change; `gpt-oss-120b` disappeared from NVIDIA's free tier during testing.
    - The number checker cannot catch a small invented integer that happens to equal some
      computed value.
    - The scope screen is a keyword list; paraphrases rely on the model's own instructions.
13. **Single-process API.** The run index is SQLite and the rate limiter is in-memory, both
    designed for one API process on a laptop or a small server, not horizontal scaling.
14. **The offline demo** covers the precomputed runs and the study-area tiles only. The offline
    basemap has no street names.
15. **`docs/parameters.md` main table is partly stale.** Some rows show `null` where
    `config/params.yaml` now sets values. `params.yaml` is the source of truth until the table is
    regenerated.
