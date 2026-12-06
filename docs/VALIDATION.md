# KerbIQ — Calibration, Sensitivity & Validation Report

> **Revision 2026-12-01 (b).** Regenerated again after: the simulated day was extended to 06:00–22:00 to cover the whole demand window (previously 52 of 328 deliveries fell after the 18:00 cut-off, and policies that moved them earlier appeared to "serve more"); KPIs now use realised rather than planned parked time; bay capacity counts legal bays at their largest single-class capacity (was the sum over classes, incl. no-stopping kerb).
>
> **Revision 2026-12-01 (a).** All results below were regenerated (`make validate`) after two corrections: (a) the kerb inventory generator mis-detected junctions and double-counted two-way kerbs, leaving only 1,552 bays on 112 of 1,425 edges (none on Commercial Street); (b) the parking choice model entered every bay segment as a separate logit alternative, so P(legal) scaled with segment count (IIA artefact). Earlier figures in this file are superseded. See DECISIONS.md.

## 1. Data Sources

- **Road network, POIs, and kerb inventory**: OpenStreetMap (OSM) extract for Commercial Street, Shivajinagar, Bengaluru (`12.9850° N, 77.6101° E`, radius `700 m`, projected to `EPSG:32643`), yielding `556` nodes, `1,425` directed edges, `124` POIs (`77` clothing, `35` restaurant, `9` other, `3` grocery), and `7,612` kerb bays on `838` edges (`4,580` legal, `3,032` no-stopping; `60.2%` legal share; `43.8 km` of kerb).
- **Simulated day**: `06:00–22:00` (`engine.sim_end_s = 79200`), matching the demand window.
- **Demand**: Synthetic Poisson delivery schedule (`328` deliveries/day across `06:00–22:00`; `165` `goods3w`, `119` `lcv`, `31` `mcv`, `13` `cargobike`) generated from `config/params.yaml`.
- **Field count status**: `data/processed/field_counts.parquet` is **not present** in this repository. Consequently, calibration was performed against **literature targets** rather than local field observations:
  - `illegal_stop_share = 0.35` (corresponding to `65%` legal-bay compliance under sparse enforcement)
  - `corridor_speed_kmh = 20.0 km/h` (mixed-traffic urban commercial corridor)
  - *Not validated against local counts*: observed hourly arrival counts, observed class-specific dwell times, observed kerb occupancy, and observed corridor travel-time distributions.

---

## 2. Calibration Method

- **Optimiser**: Optuna TPE (`TPESampler(seed=42)`, `25` trials, `2` seeds per trial `[1, 2]`), implemented in `services/sim/kerbiq/optimise/calibrate.py`.
- **Objective**: Weighted normalised squared error:
  $$\mathcal{L} = \left(\frac{\hat{s}_{\text{illegal}} - 0.35}{0.10}\right)^2 + 0.25 \left(\frac{\hat{v}_{\text{corridor}} - 20.0}{2.0}\right)^2$$
- **Choice set**: {best available legal bay within `walk_radius_m`, cruise, double-park, footpath} (nested-logit limit with a perfectly correlated legal nest).
- **Fitted parameters** (bounded within the same search ranges as before, saved to `config/params.calibrated.yaml`):
  - `choice.walk_time_coeff`: `-0.05` → **`-0.0980`**
  - `choice.double_park_coeff`: `-0.50` → **`-0.2993`**
  - `choice.footpath_park_coeff`: `-2.00` → **`-1.1702`**
  - `choice.patience_s`: `180.0` → **`174.66 s`**
  - `congestion.double_park_blockage_factor` multiplier: `1.0` → **`0.6818`**

---

## 3. Fit Quality

| Metric | Source | Target | Uncalibrated (`params.yaml`) | Calibrated (`params.calibrated.yaml`) |
|---|---|---:|---:|---:|
| `illegal_stop_share` | Literature target | `0.350` | `0.1629` | **`0.3435`** |
| `corridor_speed_kmh` | Literature target | `20.00` | `20.46` | **`20.46`** |
| `dp_minutes_total` | Diagnostic (untargeted) | — | `17.64 min` | `93.79 min` *(2-seed mean; `49.8 min` across 20 seeds)* |

- Best trial (`trial 2` of 25) achieved `loss = 0.0159`; the fitted parameters are unchanged from revision (a) (same sampler seed and best trial).
- `walk_time_coeff` (`-0.098`) sits close to its search bound (`-0.10`); the fit is adequate but this coefficient is weakly identified (see §5).
- See `docs/figures/fig4_calibration_fit.png` and `docs/tables/calibration_loss_history.csv`.

---

## 4. Sensitivity Findings

### 4.1 One-at-a-Time (OAT) Swings (`docs/tables/sensitivity_oat.csv`, calibrated baseline: compliance `65.7%`, DP `93.8 min`, 2 seeds)
| Parameter | Low → High | `compliance_rate` Swing (pp) | `dp_minutes_total` (min, low → high) |
|---|---|---:|---:|
| `adoption_rate` (Reservation) | `0.0 → 1.0` | `-24.8 pp` → `+28.9 pp` | `72.6` → `3.9` |
| `fine_prob_per_min` | `0.001 → 0.025` | `-8.5 pp` → `+1.1 pp` | `1057.6` → `0.0` |
| `fine_amount_inr` | `250 → 1000 INR` | `-3.7 pp` → `0.0 pp` | `237.7` → `1.5` |
| `demand_scale` | `0.75 → 1.25` | `-1.2 pp` → `-1.2 pp` | `59.4` → `61.6` |
| `walk_radius_m` | `75 m → 250 m` | `0.0 pp` → `0.0 pp` | `93.8` → `93.8` |

`walk_radius_m` has no effect: with the corrected inventory a legal bay almost always exists within `75 m`, and the best bay (not the number of bays) drives choice. The `demand_scale` levels regenerate the delivery schedule, so their DP minutes are not monotone with the baseline at 2 seeds.

### 4.2 Latin Hypercube Sampling (`n = 24`, `docs/tables/sensitivity_lhs.csv`)
Spearman rank correlations ($\rho$) across the 5-dimensional parameter space:
- **Compliance rate**: `adoption_rate` ($\rho = +0.997$), `walk_radius_m` ($\rho = +0.348$), `demand_scale` ($\rho = +0.319$).
- **Double-parking minutes**: `fine_prob_per_min` ($\rho = -0.560$), `demand_scale` ($\rho = +0.476$), `fine_amount_inr` ($\rho = -0.466$).
- **Mean delay (s)**: `adoption_rate` ($\rho = -0.986$), `demand_scale` ($\rho = -0.364$), `walk_radius_m` ($\rho = -0.360$).

### 4.3 20-Seed Scenario Comparison (`docs/tables/batch_summary.csv`, `batch_paired_vs_baseline.csv`)
Paired t-test vs `baseline`; bold and p shown where p < 0.05. All scenarios now face the same `328` deliveries inside the simulated day.

| Scenario | Compliance (Mean ± 95% CI) | DP Min (Mean ± 95% CI) | Delay s (Mean ± 95% CI) | CO2 kg (Mean ± 95% CI) | Served |
|---|---:|---:|---:|---:|---:|
| `baseline` | `65.8% ± 1.2%` | `49.8 ± 10.5` | `24.73 ± 0.21` | `110.77 ± 0.05` | `313.0` |
| `static_zones` | **`67.9% ± 0.7%`** (p = 0.0056) | `47.4 ± 12.1` | `24.46 ± 0.20` | `110.71 ± 0.05` | `313.0` |
| `flex_zones` | `65.8% ± 1.2%` | `49.8 ± 10.5` | `24.73 ± 0.21` | `110.77 ± 0.05` | `313.0` |
| `reservation` | `66.6% ± 1.3%` | `44.6 ± 11.1` | **`24.14 ± 0.22`** (p = 0.0021) | **`110.63 ± 0.05`** (p = 0.0014) | `313.0` |
| `dynamic_pricing` | `65.8% ± 1.2%` | `49.8 ± 10.5` | `24.73 ± 0.21` | `110.77 ± 0.05` | `313.0` |
| `offpeak` | **`82.5% ± 1.0%`** (p = 4.3e-15) | **`22.8 ± 8.7`** (p = 0.00093) | **`22.57 ± 0.18`** (p = 1.2e-13) | **`113.65 ± 0.73`** (p = 2.7e-07, higher) | `318.9` |
| `hub_cargobike` | `65.5% ± 1.2%` | **`80.2 ± 14.1`** (p = 0.0058, higher) | `24.70 ± 0.15` | **`66.54 ± 2.55`** (p = 2e-18) | `316.6` |
| `combined_example` | **`83.2% ± 0.8%`** (p = 8.5e-18) | **`0.0 ± 0.0`** (p = 1.8e-08) | **`22.55 ± 0.20`** (p = 8.3e-13) | `111.05 ± 0.80` | `317.1` |

---

## 5. Limitations

1. **No local field count dataset**: Because `field_counts.parquet` is absent, calibration matched two aggregate literature targets (`illegal_stop_share = 0.35`, `corridor_speed_kmh = 20.0`). Local field surveys (stopwatch dwell times, classified counts, and kerb occupancy) are required before claiming site-specific empirical validity.
2. **Identifiability / non-uniqueness in choice calibration**: Fitting 5 parameters to 2 scalar targets is underdetermined; `walk_time_coeff` lands near its bound (`-0.098` vs `-0.10`) and `walk_radius_m` is inert at the calibrated point.
3. **Low demand-to-supply ratio**: `328` daily deliveries (`~313` completed by `22:00`) against `4,580` legal bays means area-wide occupancy stays below 0.1%, so capacity-driven policies have no bite: `dynamic_pricing` (prices on area-wide occupancy, target 50–80%) drops to ₹0 at its first update and `flex_zones` is identical to baseline. Higher delivery and background demand, or street-level pricing, are needed to test them.
4. **Synthetic centroid depot**: All vehicles originate from the network spatial centroid rather than observed external cordon entry points.
5. **End-of-day truncation (resolved in revision b)**: the simulated day now covers the full demand window. A residual ~5% of vehicles are still en route or parked at 22:00 (`313` of `328` completed in baseline); `offpeak` completes slightly more (`318.9`) because it moves late deliveries earlier, which accounts for part of its higher total CO2. The 18–22 background flow (`0.40`) is an assumption without count data.
6. **Kerb geometry is generated, not surveyed**: bays are 6 m segments of every eligible kerb outside a 15 m junction clearance, with legal/no-stopping assigned by hash at `legal_share = 0.60`. Real kerb regulations on Commercial Street are not yet encoded.
