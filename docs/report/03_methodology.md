# Methodology

The full model specification, equations and indicator definitions are in [MODEL.md](../MODEL.md);
parameter values and sources in [parameters.md](../parameters.md) and `config/params.yaml`;
assumptions in [ASSUMPTIONS.md](../ASSUMPTIONS.md). This chapter summarises them.

## Study area and representation
OpenStreetMap network within 700 m of Commercial Street (556 nodes, 1,425 directed edges), 124 POIs,
7,612 generated kerb bays (4,580 legal). See [MODEL.md §1](../MODEL.md).

## Demand
Seeded Poisson deliveries per POI with time-of-day profiles, vehicle-class shares and lognormal
dwell (328 deliveries on the default day). [MODEL.md §2](../MODEL.md).

## Movement, congestion and blockage
Event-driven agents on time-dependent shortest paths; BPR link times with capacity lost to
double-parked vehicles. [MODEL.md §3](../MODEL.md).

## Parking choice and enforcement
Logit choice among best legal bay, cruise, double-park and footpath; probabilistic fines with
optional patrols. [MODEL.md §4–5](../MODEL.md).

## Policies and scenarios
[MODEL.md §6](../MODEL.md); scenario files in `scenarios/`; per-bay overrides.

## Indicators and statistics
Paired 20-seed comparisons with 95% t-intervals; exact Shapley ablation; NSGA-II with a budget
constraint. [MODEL.md §7](../MODEL.md).

## Software and reproducibility
Architecture in [ARCHITECTURE.md](../ARCHITECTURE.md); determinism and conservation tests;
performance in [PERFORMANCE.md](../PERFORMANCE.md).
