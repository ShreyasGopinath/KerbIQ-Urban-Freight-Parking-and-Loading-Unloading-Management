# KerbIQ

**A digital twin and policy lab for urban freight kerb management** on Commercial Street,
Shivajinagar, Bengaluru.

Goods deliveries in dense Indian commercial streets mostly stop wherever they can: in the live
lane (double-parking) or on the footpath. KerbIQ simulates a working day of deliveries, parking
choice, lane blockage, congestion and emissions. It lets you test kerb policies before trying
them on the street: loading zones, flex zones, reservations, dynamic pricing, off-peak
incentives, micro-hubs, enforcement and changes to single bays. It compares the results with
confidence intervals.

![Replay of the simulated peak hour](docs/screenshots/replay-peak-overview.png)

| Kerb Inspector | Compare | Pareto Explorer | Impact Report |
|---|---|---|---|
| ![](docs/screenshots/inspector-desktop.png) | ![](docs/screenshots/compare-desktop.png) | ![](docs/screenshots/pareto-desktop.png) | ![](docs/screenshots/report-desktop.png) |

**What's inside**
- A deterministic mesoscopic agent-based simulation (Python): seeded, with every parameter in
  [`config/params.yaml`](config/params.yaml) and its source or ASSUMPTION flag. Equations are in [docs/MODEL.md](docs/MODEL.md).
- A FastAPI service ([docs/API.md](docs/API.md)) and a Next.js app:
  - 3D replay of every vehicle
  - Kerb Inspector
  - Policy Lab
  - A/B Compare with cost of inaction
  - NSGA-II Pareto Explorer
  - Impact Report (print to PDF)
  - Cinematic Demo Mode
  - Policy Copilot that explains only numbers computed by the simulation
- Honest scope: [docs/LIMITATIONS.md](docs/LIMITATIONS.md). Results compare policies on a simulated
  weekday; they are not forecasts.

## Quick start (Docker: recommended)

Needs [Docker Desktop](https://www.docker.com/products/docker-desktop/) (or Docker Engine with
Compose v2), about 3 GB of free disk and ports 3000 and 8000 free.

```bash
git clone https://github.com/YOUR_USERNAME/KerbIQ-Urban-Freight-Parking-and-Loading-Unloading-Management.git kerbiq && cd kerbiq
docker compose up --build
```

Open **http://localhost:3000**, then press **Load demo bundle** (or open **Demo** for the guided tour).

- The first build takes about 2–4 minutes; later starts take seconds.
- On first start the API unpacks the precomputed demo runs
  (`demo/kerbiq-demo-runs.tar.xz`, 9.7 MB) into the `runs` volume, so every screen has data at once.
- To stop: `docker compose down`. Add `-v` to also delete run outputs; the demo snapshot unpacks again next time.

| Service | URL | Notes |
|---|---|---|
| Web app | http://localhost:3000 | Next.js production server |
| API | http://localhost:8000 | `/docs` for interactive OpenAPI, `/health` |

**Optional: live Policy Copilot.** Copy `.env.example` to `.env` and fill in the three `KERBIQ_COPILOT_*` lines. The
Copilot works with any OpenAI-compatible provider: set `KERBIQ_COPILOT_PROVIDER` to `cerebras`, `nvidia`, `groq`, `openrouter`, `sambanova` or `together`. Then run
`docker compose up -d`. Without a key, every other feature works and the Copilot offers recorded
answers only. The key stays on the server; it is never sent to the browser or logged.

## Sign-in

KerbIQ supports one invited account. Create it with
`services/sim/.venv/bin/python scripts/add_user.py`, which writes a scrypt password hash and a
signing key to `.env`. Then restart the API (or `docker compose up -d`).
- Once an account exists, **every API endpoint except `/health` requires sign-in**, and the web
  app opens on a sign-in page.
- Without an account (fresh clone, local development), sign-in is off.

## Deploying (free)

Web app on **Vercel**, API on a **Hugging Face Space**, both behind sign-in. Step-by-step instructions: [docs/DEPLOY.md](docs/DEPLOY.md).

## Development setup (without Docker)

Needs Python 3.12 with [uv](https://docs.astral.sh/uv/), Node 22+ and pnpm.

```bash
make setup     # uv sync + pnpm install
make dev       # API on :8000 (loads .env) + web on :3000
make check     # ruff, mypy, pytest (coverage gate), web typecheck + lint
```

| Command | What it does |
|---|---|
| `make sim SCENARIO=scenarios/baseline.yaml SEEDS=20` | Batch-run a scenario |
| `make demo-full` then `make pack-demo` | Regenerate all demo runs (~20 min) and the committed snapshot |
| `make optimise` | NSGA-II policy study |
| `make data` | Rebuild network, kerb inventory and demand from OpenStreetMap (needs internet) |
| `make offline` | Snapshot API responses and basemap tiles for a fully offline web demo |
| `make demo-check` | Verify every demo asset and that the app starts ([scripts/demo_check.py](scripts/demo_check.py)) |
| `make copilot-check` | One-request check of the Copilot provider, key and model |
| `scripts/build_report.sh` | Assemble the report in `docs/report/` (PDF if pandoc is installed) |

## Documentation

**New here? Start with the [User manual](docs/USER_MANUAL.md):** a guided tour of every screen, with the project explained along the way.

- [Architecture](docs/ARCHITECTURE.md)
- [Model and equations](docs/MODEL.md)
- [Parameters](docs/parameters.md)
- [Assumptions](docs/ASSUMPTIONS.md)
- [Calibration and validation](docs/VALIDATION.md)
- [Performance](docs/PERFORMANCE.md)
- [API](docs/API.md)
- [Data schema](docs/DATA_SCHEMA.md)
- [Limitations](docs/LIMITATIONS.md)
- [Future work](docs/FUTURE_WORK.md)
- [Decisions log](docs/DECISIONS.md)
- [Report skeleton](docs/report/)
- [Deployment](docs/DEPLOY.md)

## Licences and attribution

- Map data © [OpenStreetMap contributors](https://www.openstreetmap.org/copyright), available
  under the Open Database License (ODbL 1.0).
- Basemap tiles: [OpenFreeMap](https://openfreemap.org), using the [OpenMapTiles](https://openmaptiles.org) schema (© OpenMapTiles).
  The offline study-area tiles come from the same source.
- Built with open-source libraries including FastAPI, NumPy, pandas, GeoPandas, NetworkX, OSMnx,
  Optuna, SciPy, Next.js, React, MapLibre GL JS, deck.gl, D3 and Framer Motion. The full list with
  versions and licences is on the in-app **About** page, generated by
  `scripts/gen_licenses.py` from installed package metadata.
- KerbIQ's own licence: _not yet chosen by the author_.
