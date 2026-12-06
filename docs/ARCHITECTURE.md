# KerbIQ architecture

```mermaid
flowchart LR
  subgraph Data["Data pipeline (make data)"]
    OSM[(OpenStreetMap)] --> NET[data/network.py<br/>OSMnx graph]
    OSM --> POI[data/pois.py]
    NET --> KERB[data/kerb.py<br/>bay inventory]
    POI --> DEM[data/demand.py<br/>Poisson deliveries]
  end
  subgraph Sim["Simulation (services/sim/kerbiq)"]
    CFG[config/params.yaml] --> ENG
    SCN[scenarios/*.yaml] --> POL[policies/*<br/>composer]
    NET & KERB & DEM --> ENG[engine/<br/>event-driven mesoscopic]
    POL --> ENG
    ENG --> OUT[(runs/&lt;id&gt;/<br/>parquet + json)]
    OPT[optimise/<br/>NSGA-II, calibration,<br/>sensitivity, ablation] --> ENG
  end
  subgraph API["FastAPI (kerbiq/api)"]
    STORE[RunStore<br/>SQLite index + process pool]
    R1[routes_geo / replay / lab /<br/>insight / copilot]
    COP[copilot/<br/>guard · tools · verifier]
  end
  subgraph Web["Next.js (apps/web)"]
    UI[Replay · Inspector · Lab ·<br/>Compare · Pareto · Report ·<br/>Demo · Copilot · About]
  end
  OUT --> STORE --> R1
  R1 -->|REST · SSE · WebSocket| UI
  COP -->|OpenAI-compatible HTTPS| LLM[(Model provider)]
  R1 --- COP
  UI -->|vector tiles| TILES[(OpenFreeMap /<br/>offline tiles)]
```

## Components

| Component | Location | Responsibility |
|---|---|---|
| Parameters | `config/params.yaml`, `kerbiq/config.py` | Every model parameter with source/ASSUMPTION; Pydantic-validated `SimParams`. |
| Data pipeline | `kerbiq/data/` | OSM network → kerb bay inventory (6 m segments, legal/no-stopping) → POIs → seeded Poisson delivery schedule. Outputs in `services/sim/data/processed/` (committed). |
| Engine | `kerbiq/engine/` | Event queue (`events.py`), vehicle routing (`routing.py`), BPR congestion with double-parking blockage (`congestion.py`), parking choice logit (`choice.py`), enforcement patrols (`enforcement.py`), KPIs and time bins (`kpis.py`, `kpi_bins.py`), outputs (`io.py`). One seed = one deterministic simulated day. |
| Policies | `kerbiq/policies/` | Static zones, flex zones, reservation, dynamic pricing, off-peak incentive, micro-hub, composed by `composer.py`; hooks for admission and price. |
| Scenarios | `kerbiq/engine/scenario.py`, `scenarios/` | Scenario schema (policies, enforcement, per-bay overrides), scenario card with config/scenario hashes. |
| Optimisation | `kerbiq/optimise/` | Optuna NSGA-II policy study with budget constraint, calibration (TPE), OAT/LHS sensitivity, Shapley ablation, batch runs. |
| Run store | `kerbiq/api/store.py` | SQLite run index, background `ProcessPoolExecutor` (2 workers), demo snapshot unpack + registration on start. |
| API routes | `kerbiq/api/routes_*.py` | Geometry, replay payloads (compact typed arrays), lab/compare/economics, insight (bay profile, impact, docs), copilot. See [API.md](API.md). |
| Copilot | `kerbiq/copilot/` | OpenAI-compatible client, scope/secret guard, proposal validation, five read-only tools, numeric verifier with footnotes, templated fallback, policy brief. |
| Web app | `apps/web/` | Next.js 16 App Router, MapLibre (v5) + deck.gl interleaved layers, TanStack Query, zustand stores, framer-motion; typed client generated from OpenAPI (`make types`). |
| Offline mode | `scripts/export_demo_bundle.py`, `scripts/fetch_offline_tiles.py` | API snapshot + study-area tiles so the web demo runs with no API or internet. |
| Packaging | `services/sim/Dockerfile`, `apps/web/Dockerfile`, `docker-compose.yml` | Two images; `runs` volume; demo snapshot unpacked on first start. |

## Key flows

- **Replay:** the web app requests `/runs/{id}/trajectories`, `/edge-speeds`, `/stops` and `/timeseries`
  as compact arrays. A Web Worker decodes trajectories, and a `requestAnimationFrame` loop updates
  deck.gl layers without React state per frame.
- **New run:** `POST /runs` validates the scenario and queues it in the process pool. Progress
  arrives over `/ws/runs/{id}`, and the outputs are written to `runs/<id>/`.
- **Copilot:** `POST /copilot/chat` (SSE) runs, in order:
  1. a scope and secret screen;
  2. a tool loop (`propose_scenario`, then `run_scenario` / `compare_runs` / …);
  3. verification of every number in the reply;
  4. one regeneration if needed, else the templated fallback.
- **Determinism:** each run takes an explicit seed (`numpy.random.Generator`). Same seed and config
  give identical outputs, pinned by tests.
