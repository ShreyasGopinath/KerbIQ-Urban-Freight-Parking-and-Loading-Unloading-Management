# KerbIQ model

A mesoscopic, event-driven, agent-based model of one weekday (06:00–22:00) of goods deliveries
around Commercial Street, Shivajinagar.
- **Agents:** delivery vehicles.
- **Vehicle routes:** link-level travel times on an OpenStreetMap network.
- **Background traffic:** not modelled as agents. It enters as a time-of-day share of each link's capacity.

Every symbol below maps to a key in [`config/params.yaml`](../config/params.yaml). The
[parameter reference](parameters.md) gives units and sources, and [ASSUMPTIONS.md](ASSUMPTIONS.md)
lists the open assumptions. Calibrated values are in `config/params.calibrated.yaml` ([VALIDATION.md](VALIDATION.md)).
Code references are to `services/sim/kerbiq/`.

## 1. Supply: network and kerb (`data/network.py`, `data/kerb.py`)
- **Network:** a directed OSM graph within 700 m of the study centre, projected to EPSG:32643. It has
  556 nodes and 1,425 edges. Each edge $e$ has free-flow time $t_{0,e}=L_e/v_{ff,e}$ and base
  capacity $c_e$ (lanes × per-lane capacity by highway class).
- **Kerb bays:** 6 m segments of every eligible kerb, excluding 15 m either side of junctions.
  Two-way streets offer the nearside (left) kerb; one-way streets offer both kerbs.
  - Each bay is assigned legal or no-stopping by a deterministic hash with share $\lambda$ = `kerb.legal_share` (0.60).
  - This gives 7,612 bays: 4,580 legal and 3,032 no-stopping.
  - A bay holds at most its largest single-class capacity at once.

## 2. Demand (`data/demand.py`)
For each point of interest $i$ (124 POIs), the number of deliveries per day is
$$N_i \sim \text{Poisson}(r_{c(i)}\,s),$$
- $r$ is `demand.delivery_rates_per_day` by category.
- $s$ is `demand.demand_scale`.

Arrival time is drawn from the category's four time-of-day buckets (`demand.tod_profiles`),
uniform within a bucket. The vehicle class comes from `demand.vehicle_class_shares`. Planned dwell is
$$D \sim \text{LogNormal}(\mu_k,\sigma_k)\ \text{minutes},\quad D \in [D_{\min},D_{\max}],$$
with $\mu_k,\sigma_k$ from `dwell.lognormal_params` per class $k$, clipped to $[1, 240]$ min.
The default day has 328 deliveries.

## 3. Movement and congestion (`engine/congestion.py`, `engine/routing.py`)
Vehicles leave a central depot node (ASSUMPTION) and follow time-dependent shortest paths. Link
travel time follows the BPR function with double-parking blockage:
$$t_e = t_{0,e}\left[1+\alpha\left(\frac{\hat v_e + \phi(t)\,c_e}{c_e\,(1-\min(b_e,\bar b))}\right)^{\beta}\right],$$
- $\alpha=0.15$, $\beta=4$ (BPR); $\bar b$ = `congestion.blockage_cap` (0.9).
- $\phi(t)$ is the background-flow share by time of day (`congestion.background_flow_tod`).
- $b_e=\sum_{j\in DP_e}\beta_{k(j)}$ sums `double_park_blockage_factor` over vehicles double-parked on $e$.
- $\hat v_e$ is an exponential moving average of the agents' exit flow. On each exit:
  $\hat v \leftarrow (1-\kappa)\hat v + \kappa\,(3600/\Delta t)$, with $\kappa = 1-e^{-\Delta t/\tau}$.

## 4. Parking choice (`engine/choice.py`)
On arrival, a vehicle chooses among four alternatives with a multinomial logit:
1. the **best legal bay**: the highest-utility free, admissible bay within $R$ = `walk_radius_m`;
2. **cruise** and retry;
3. **double-park** in the lane;
4. **footpath**.

The legal bays enter as a single alternative, the limit of a nested logit with a perfectly
correlated legal nest. This avoids the IIA artefact where the probability of parking legally grows
with the number of bay segments.

$$U_{\text{bay}} = \beta_w \frac{d}{v_w} + \beta_p\,p + \beta_o\,\frac{n_{\text{occ}}}{\text{cap}},\qquad
U_{\text{cruise}} = \beta_{\text{wait}}\,\Delta_c\,(r+1)$$
$$U_{\text{double}} = \beta_{dp} + \beta_p\,\pi\,\max(D,0.1)\,F,\qquad U_{\text{footpath}} = \beta_{fp},\qquad
P_a = \frac{e^{U_a}}{\sum_{a'} e^{U_{a'}}}$$

| Symbol | Meaning |
|---|---|
| $d$ | walk distance to the bay |
| $v_w$ | walk speed (1.3 m/s) |
| $p$ | price (INR) from the active policy |
| $r$ | search retries so far, up to `max_search_retries` |
| $\Delta_c$ | `cruise_wait_step_s` |
| $\pi$ | fine probability per minute |
| $F$ | fine amount |
| $D$ | planned dwell (min) |

Calibrated coefficients:
- $\beta_w=-0.098$
- $\beta_p=-0.1$
- $\beta_o=-1.5$
- $\beta_{\text{wait}}=-0.02$
- $\beta_{dp}=-0.299$
- $\beta_{fp}=-1.170$

## 5. Enforcement (`engine/enforcement.py`)
Every tick of length $\Delta$ (min), each illegally parked vehicle is fined with probability
$$P_{\text{fine}} = 1 - e^{-\pi(t)\,\Delta},\qquad \pi = \pi_0 \times \text{intensity\_scale}\ \ (\le 1),$$
- With patrol units configured, only vehicles within the detection radius of an active patrol are eligible.
- A fine adds $F$ to the vehicle's cost. If `force_depart_on_fine` is set, the vehicle departs early.

## 6. Policies (`policies/`)
Policies modify supply or behaviour through hooks for admission, price, demand timing and fleet:
- **static zones:** $n$ dedicated loading bays chosen by highest demand or worst illegal parking;
- **flex zones:** time-windowed class rules;
- **reservation:** booked slots with adoption and no-show rates;
- **dynamic pricing:** price stepped each interval toward a target occupancy band;
- **off-peak incentive:** shifts a share of deliveries into discount windows;
- **micro-hub:** consolidates a share of trips onto cargo bikes or handcarts with shorter dwell;
- **enforcement** overrides and **per-bay overrides**.

Policies compose; see `policies/composer.py`.

## 7. Indicators (`engine/kpis.py`)

| KPI | Definition |
|---|---|
| Double-parking minutes | $\sum_j$ realised parked time of double-parked vehicles (veh-min/day) |
| Compliance | share of served deliveries parked in a legal bay |
| Mean delay | $\overline{\max(T_{\text{en route}} - L/v_{\text{ref}},0)}$, with $v_{\text{ref}}$ = `delay_reference_speed_kmh` |
| Vehicle-hours lost | $\sum \text{delay}/3600$ |
| CO₂e | $\sum_j \left(\text{km}_j\,e_k + \text{idle min}_j\,g_k\right)$, with `co2_g_per_km`, `idling_co2_g_per_min` |
| Equity (Gini) | Gini of realised dwell times across vehicles |
| Revenue / fines | price paid × occupied hours; fines issued |
| Net city benefit | revenue + fines − programme cost − vehicle-hours lost × value of time (`economics`) |

Statistics across seeds: means with 95% t-intervals. Policy comparisons are paired over common
seeds (`/compare`, `/impact`). Component contributions use exact Shapley values over all policy
subsets (`optimise/ablation.py`).

## 8. Determinism and conservation
- Every run takes an explicit seed for a `numpy.random.Generator`. Same seed and config give
  identical outputs (tests pin this).
- Conservation tests check that bay occupancy never exceeds capacity, no vehicle is in two places
  at once, and time is monotonic.
