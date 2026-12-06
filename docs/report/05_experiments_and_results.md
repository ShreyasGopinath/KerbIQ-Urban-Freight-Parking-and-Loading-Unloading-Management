# Experiments and results

All figures and tables below are inserted automatically by `scripts/build_report.sh` from
`docs/figures/` and `docs/tables/` (regenerate them with `make validate`); every number comes from
simulation output files.

## Experimental design
- Scenarios: `scenarios/*.yaml` (baseline P0, static zones, flex zones, reservation, dynamic pricing,
  off-peak, micro-hub, combined package).
- 20 seeds per scenario, paired comparisons against the baseline.
- NSGA-II study: 80 trials × 3 seeds, budget cap ₹20,000/day ([PERFORMANCE.md](../PERFORMANCE.md)).

## Figures
<!-- AUTO:FIGURES -->

## Tables
<!-- AUTO:TABLES -->

## Key results
<!-- Write from the tables above: headline effects with 95% CIs, which policies matter (Shapley),
the Pareto trade-offs. Do not introduce numbers that are not in these tables or the app. -->
