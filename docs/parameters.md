# KerbIQ — Parameter Reference

All parameters live in `config/params.yaml`. This table mirrors them for quick reference.

| Name | Section | Default | Unit | Source |
|------|---------|---------|------|--------|
| `bbox_north/south/east/west` | network | null | degrees | OSM — set before first run |
| `crs` | network | EPSG:32643 | — | UTM Zone 43N for Bengaluru |
| `arrival_rates` | demand | {} | vehicles/hour | ASSUMPTION |
| `classes` | vehicles | {} | m | ASSUMPTION |
| `lognormal_params` | dwell | {} | minutes | ASSUMPTION |
| `walk_time_coeff` | choice | null | disutility/s | ASSUMPTION |
| `price_coeff` | choice | null | disutility/INR | ASSUMPTION |
| `occupancy_coeff` | choice | null | — | ASSUMPTION |
| `bpr_alpha` | congestion | 0.15 | — | BPR (1964) / HCM |
| `bpr_beta` | congestion | 4.0 | — | BPR (1964) / HCM |
| `double_park_blockage_factor` | congestion | null | fraction [0,1] | ASSUMPTION |
| `fine_probability_per_min` | enforcement | null | probability/min | ASSUMPTION |
| `fine_amount_inr` | enforcement | null | INR | ASSUMPTION |
| `detection_radius_m` | enforcement | 100.0 | m | ASSUMPTION |
| `patrol_speed_kmh` | enforcement | 15.0 | km/h | ASSUMPTION |
| `force_depart_on_fine` | enforcement | false | bool | ASSUMPTION |
| `intensity_scale` | enforcement | 1.0 | multiplier | ASSUMPTION |
| `co2_g_per_km` | emissions | {} | g CO₂e/km | CPCB/ARAI (2023) |
| `idling_co2_g_per_min` | emissions | {} | g CO₂e/min | ASSUMPTION |
| `driver_vot_inr_per_hr` | economics | null | INR/hour | ASSUMPTION |
| `default_price_inr_per_15min` | economics | 0 | INR | Baseline (free kerb) |
| `edge_speed_sample_s` | engine | 60 | s | OUTPUT ONLY: replay speed-ratio sampling cadence; no effect on dynamics |
| `sim_end_s` | engine | 79200 (22:00) | s | Covers the demand window 06–22 (was 64800) |
| `background_flow_tod` | congestion | [0.35, 0.25, 0.40, 0.40] | fraction of c_base | ASSUMPTION; 18–22 bucket added, = 14–18 |
| `delay_reference_speed_kmh` | congestion | 25 | km/h | ASSUMPTION (= tertiary free-flow speed); was hard-coded in kpis.py |
| `walk_speed_m_s` | choice | 1.3 | m/s | Fruin (1971) / HCM pedestrian speed; was hard-coded in choice.py |
| `cruise_wait_step_s` | choice | 60 | s | ASSUMPTION; was hard-coded in choice.py |
| `fuel_price_inr_per_l` | economics | 90 | INR/L | ASSUMPTION; cost-of-inaction counter only |
| `co2_kg_per_litre_fuel` | economics | 2.68 | kg CO₂/L | IPCC 2006 diesel factor; counter only |

### economics.programme_costs (ASSUMPTION, INR/day)
| key | value |
|---|---|
| static_bay_inr_per_day | 200 |
| flex_bay_inr_per_day | 60 |
| reservation_system_inr_per_day | 1000 |
| micro_hub_inr_per_day_full_share | 8000 |
| enforcement_inr_per_day_per_intensity | 2000 |

### copilot (assistant behaviour; not model dynamics)
| key | value | source |
|---|---|---|
| default_run_seeds | 5 | brief requirement |
| max_tool_rounds | 6 | ASSUMPTION |
| request_timeout_s | 120 | ASSUMPTION (free-tier latency measured 30–110 s) |
| run_timeout_s | 900 | ASSUMPTION (5 seeds, 2 pool workers, < 60 s/seed target) |
| max_tokens | 2048 | ASSUMPTION |
| temperature | 0.2 | ASSUMPTION |
| rate_limit_requests / rate_limit_window_s | 10 / 60 | ASSUMPTION |
| verifier_rel_tol | 0.001 | ASSUMPTION (float noise; 0.005 was too loose) |
| limits.max_price_inr_per_hr | 200 | ASSUMPTION |
| limits.max_fine_inr | 5000 | ASSUMPTION |
| limits.max_bays_per_policy | 200 | ASSUMPTION |
| limits.max_enforcement_intensity | 5.0 | ASSUMPTION |
| limits.max_patrol_units | 10 | ASSUMPTION |
| limits.max_fee_inr | 500 | ASSUMPTION |

### auth (access control; not model dynamics)
| key | value | source |
|---|---|---|
| token_ttl_h | 12 | ASSUMPTION (one working day) |
| login_attempts_per_window / login_window_s | 5 / 60 | ASSUMPTION (slows password guessing) |
