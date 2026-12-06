# Future work

Ordered by how much each item would improve the scientific defensibility of results.

## Evidence
1. **Field survey and validation.** No survey template exists in this repository yet; the loader expects `data/processed/field_counts.parquet` (see `kerbiq/optimise/calibrate.py`).
   - Run classified kerbside counts, stopwatch dwell times, occupancy sweeps and corridor travel
     times on Commercial Street.
   - Load them as `data/processed/field_counts.parquet` and re-run `make validate`.
   - Targets: hourly arrivals by class, dwell distributions, legal share, double-parking minutes and speed.
2. **Real kerb regulations.** Encode actual no-stopping, loading and parking rules (BTP / BBMP
   notifications, site survey) in place of hashed legal shares. Per-bay overrides already support this.
3. **Programme cost data.** Replace placeholder costs with BBMP / BTP figures (signage, marking,
   staffing, booking platform, hub operation). Then re-run the Impact Report and the optimiser.
4. **Verified literature base.** Add `docs/LITERATURE.md` with checked citations for every
   parameter source, then populate the report references.

## Model
5. **Demand realism:**
   - observed or OD-based origins in place of the centroid depot;
   - multi-stop tours;
   - store-level demand calibrated to counts;
   - weekday and weekend variants.
6. **Street-level pressure.** Raise demand or narrow the kerb supply to the busiest streets so
   capacity-driven policies (pricing, flex zones) can be tested meaningfully. Add street-level
   occupancy targets for dynamic pricing.
7. **Background traffic and junctions:** agent-based or queue-based background flow, signal
   timing, spillback.
8. **Pedestrian and footpath conflict** indicators for footpath parking.
9. **Uncertainty:** propagate parameter uncertainty (LHS ranges) into headline comparisons, not
   only seed variation. Use 20-seed re-evaluation of Pareto points.

## Product
10. **Copilot:**
    - pick a production model;
    - add a native Anthropic client with strict tool schemas if Claude is chosen;
    - record offline answers;
    - widen the evaluation set.
11. **Multi-user deployment:** a Postgres run index, a shared rate limiter, authentication, and a
    job queue in place of the in-process pool.
12. **Report:** add the BibTeX and citation workflow once LITERATURE.md exists. Allow optional
    server-side PDF generation.
13. **Other districts:** parameterise the study area and rebuild with `make data`. Requires local
    calibration for each site.
