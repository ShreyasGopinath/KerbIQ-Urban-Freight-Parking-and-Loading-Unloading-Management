# /sim-sanity

After running any simulation batch, verify conservation invariants:

1. **Bay occupancy ≤ capacity** — at every timestep, no bay has more vehicles than its rated capacity.
2. **No vehicle in two places** — each vehicle ID appears in at most one bay (or on a link) at any timestep.
3. **Time monotonic** — event timestamps are strictly non-decreasing within each vehicle's trajectory.
4. **Emissions non-negative** — all emission values ≥ 0.
5. **Seed reproducibility** — running the same scenario with the same seed twice produces byte-identical output files.

Run the conservation test suite:
```bash
make test -k conservation
```

Report any violations as bugs — do not proceed to analysis until all pass.
