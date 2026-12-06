# KerbIQ — Data Schema

## `data/processed/deliveries.parquet`

One row = one delivery event (a vehicle dispatched to a POI).

| Column | Type | Unit | Description |
|--------|------|------|-------------|
| `delivery_id` | int64 | — | Unique sequential ID per simulation run |
| `poi_id` | string | — | POI identifier (joins to `pois.parquet`) |
| `edge_u` | int64 | — | OSM start-node ID of the nearest edge |
| `edge_v` | int64 | — | OSM end-node ID of the nearest edge |
| `edge_key` | int64 | — | OSMnx multi-edge key (0 for most edges) |
| `offset_m` | float64 | metres | Distance along edge from node u to delivery point |
| `arrival_time_s` | float64 | seconds since midnight | When the vehicle arrives at the POI |
| `dwell_s` | float64 | seconds | Time the vehicle occupies a bay or double-parks |
| `vehicle_class` | string | — | One of: `handcart`, `cargobike`, `goods3w`, `lcv`, `mcv` |
| `seed` | int64 | — | Random seed used to generate this row (for traceability) |

Rows are sorted by `arrival_time_s` (ascending).

---

## `data/processed/pois.parquet`

One row = one delivery-relevant point of interest.

| Column | Type | Unit | Description |
|--------|------|------|-------------|
| `poi_id` | string | — | Unique identifier (`poi_0`, `poi_1`, …) |
| `name` | string | — | OSM name tag (may be null) |
| `_osm_tag` | string | — | Raw OSM tag value used to fetch this POI |
| `category` | string | — | Mapped delivery category (grocery, restaurant, …) |
| `geometry_wkt` | string | WGS84 WKT | Point geometry stored as WKT for parquet compatibility |
| `edge_u` | int64 | — | Nearest network edge start node |
| `edge_v` | int64 | — | Nearest network edge end node |
| `edge_key` | int64 | — | Multi-edge key |
| `offset_m` | float64 | metres | Distance along edge from node u to snapped point |
| `delivery_rate_per_day` | float64 | deliveries/day | Expected daily delivery count (from config) |

---

## `data/processed/kerb_inventory.geojson`

One feature = one kerb bay (LineString geometry, offset from edge centreline).

| Property | Type | Description |
|----------|------|-------------|
| `bay_id` | string | Unique ID: `{u}_{v}_{key}_{side}_{i}` |
| `edge_u` | int | Parent edge start node |
| `edge_v` | int | Parent edge end node |
| `edge_key` | int | Multi-edge key |
| `side` | string | `L` (left) or `R` (right) relative to edge direction. Two-way edges carry only `L` (nearside kerb, left-hand traffic); one-way edges carry both |
| `length_m` | float | Bay length in metres |
| `legal_flag` | int | 1 = legal kerb stop, 0 = no-parking zone |
| `allowed_classes` | list[str] | Vehicle classes permitted |
| `schedule` | string | Hours when bay is active (`HH:MM-HH:MM`) |
| `price_per_hour` | float | Kerb price in INR/hour (0 = free) |
| `cap_{class}` | int | Capacity in vehicles for each class (one column per class) |
| `centroid_x` | float | Bay centroid easting (projected CRS) |
| `centroid_y` | float | Bay centroid northing (projected CRS) |

---

## `data/processed/network.graphml`

OSMnx `MultiDiGraph` saved as GraphML.
Added attributes beyond OSM defaults:

| Edge attribute | Type | Description |
|----------------|------|-------------|
| `speed_kmh` | float | Imputed or observed speed (km/h) |
| `lanes_int` | int | Imputed or observed lane count |
| `capacity_veh_h` | float | Computed capacity (veh/h) = lanes × base_cap |

## `runs/<run>/edge_speeds.parquet`

One row per network edge (sorted by `(u, v, key)`), written by `EdgeSpeedRecorder`.

| Column | Type | Unit | Description |
|--------|------|------|-------------|
| `edge_u`, `edge_v`, `edge_key` | int64 | — | Edge key (matches `network_edges.geojson`) |
| `speed_ratio` | list[float32] | ratio (0, 1] | Mean of free-flow time ÷ BPR travel time per `timeseries_bin_s` bin, sampled every `edge_speed_sample_s`; aligned with `timeseries.parquet` bins |

## `runs/<run>/events.parquet` — `bay_id`

`bay_id` is set on PARK_START (4) / PARK_END (5) rows with `mode == "legal"` (null otherwise) and on nothing else. Runs produced before 2026-12-01 have it null; `/runs/{id}/bay-occupancy` then returns no intervals.

## `runs/<run>/timeseries.parquet` — economics columns (2026-12-02)

| Column | Unit | Description |
|---|---|---|
| `veh_hours_lost` | veh-h | Delay incurred in the bin (each served vehicle's delay spread over its trip) |
| `co2_kg` | kg | CO₂ emitted in the bin (travel over the trip, idling over the actual stop) |
| `fines_inr` | INR | Fines issued in the bin (served vehicles) |

Sums over bins equal `kpis.json` totals (`tests/test_kpi_bins.py`).

## `runs/demo/` (from `make demo-full`)

| Path | Run id | Content |
|---|---|---|
| `<scenario>/` | `demo_<scenario>` | Replay run, seed 1 |
| `batches/<scenario>/seed_<n>/` | `demo_batch_<scenario>` | Seeds 1–20 |
| `pareto_front.json`, `demo_optuna.db` | — | NSGA-II study (80 trials × 3 seeds) |
| `pareto/trial_<n>/` | `demo_pareto_<n>` | Replay of each Pareto policy |
| `ablation.json` | — | Subset means and Shapley values for `combined_example` |

## Phase 5d additions (2026-12-03)
- `events.parquet` — new column `price` (float, INR/h): price paid at PARK_START for legal stops; null otherwise. Revenue = price × occupied hours.
- `scenario_card.json` — new keys `scenario` (full Scenario as JSON) and `scenario_sha256`.
- Scenario YAML — optional `bay_overrides: [{bay_id, legal_flag?: 0|1, allowed_classes?: [...], price_per_hour?: 0–1000}]`; unknown `bay_id` is an error.
- `apps/web/public/demo-bundle/<key>.json` (git-ignored, `make offline`) — snapshot of API GET responses; key = request path with leading `/` removed and `[^A-Za-z0-9._-]` replaced by `_`; `index.json` lists keys.
- `apps/web/public/offline/tiles/{z}/{x}/{y}.pbf` — OpenMapTiles vector tiles z12–15 for the study bbox (SOURCE.txt records origin and licence).

## Copilot (2026-12-04)
- `POST /copilot/chat` → `text/event-stream`; each `data:` line is one JSON event: `status{text}`, `tool{name,status}`, `proposal{proposal_id,summary[],scenario}`, `run{run_id,status,seeds?}`, `final{kind: answer|refusal|clarification|blocked|fallback, text, footnotes[{id,source}], verified, reason?}`, `error{code,message}`.
- `apps/web/public/copilot-recordings/index.json` `{recordings:[{id,question,model,recorded_at}]}`; `<id>.json` `{id,question,model,provider,recorded_at,events[]}` (events exactly as streamed).
