.PHONY: setup check test dev data sim optimise validate types demo demo-full offline copilot-check pack-demo demo-check docker-up

UV  := $(HOME)/.local/bin/uv
SIM := services/sim

# Install all dependencies
setup:
	$(UV) sync --directory $(SIM)
	pnpm install --dir apps/web

# Run all checks (ruff, mypy, pytest, web typecheck + lint)
check:
	cd $(SIM) && $(UV) run ruff check kerbiq tests
	cd $(SIM) && $(UV) run mypy kerbiq
	cd $(SIM) && $(UV) run pytest tests --tb=short -q
	pnpm -C apps/web run typecheck
	pnpm -C apps/web run lint

# Run Python tests with coverage
test:
	cd $(SIM) && $(UV) run pytest tests --cov=kerbiq --cov-report=term-missing -q
	# Gate: model core (engine + policies) must stay at >= 85% line coverage
	cd $(SIM) && $(UV) run coverage report --include='kerbiq/engine/*,kerbiq/policies/*' --fail-under=85

# Start API (background) and web dev server
dev:
	set -a; [ -f .env ] && . ./.env; set +a; cd $(SIM) && $(UV) run uvicorn kerbiq.api:app --reload --port 8000 &
	pnpm -C apps/web dev

# Run the full data pipeline (network → POIs → kerb → demand → preview)
# First run requires internet; subsequent runs use the cache.
data:
	cd $(SIM) && $(UV) run python -m kerbiq.data.network
	cd $(SIM) && $(UV) run python -m kerbiq.data.pois
	cd $(SIM) && $(UV) run python -m kerbiq.data.kerb
	cd $(SIM) && $(UV) run python -m kerbiq.data.demand
	cd $(SIM) && $(UV) run python ../../scripts/preview_data.py

# Run a single simulation
# Usage: make sim SCENARIO=scenarios/baseline.yaml SEED=1 OUT=runs/baseline_s1
SCENARIO ?= scenarios/baseline.yaml
SEED ?= 1
OUT ?= runs/baseline_s$(SEED)
sim:
	cd $(SIM) && $(UV) run python -m kerbiq.engine.run \
	    --scenario ../../$(SCENARIO) --seed $(SEED) --out ../../$(OUT) \
	    --params ../../config/params.yaml \
	    --graph ../../data/processed/network.graphml \
	    --kerb ../../data/processed/kerb_inventory.geojson \
	    --deliveries ../../data/processed/deliveries.parquet

# Run the Optuna optimisation study
optimise:
	cd $(SIM) && $(UV) run python -m kerbiq.optimise.study --trials 80 --seeds 3 --jobs 2

# Regenerate calibration, sensitivity, 20-seed batch tables, and figures
validate:
	cd $(SIM) && $(UV) run python -m kerbiq.optimise.validate

# Regenerate apps/web/lib/api-types.ts from the FastAPI OpenAPI schema
types:
	$(SIM)/.venv/bin/python scripts/export_openapi.py
	pnpm -C apps/web run gen:types

# Re-run the six precomputed demo scenario runs (keeps the existing Pareto front)
demo:
	PYTHONPATH=$(SIM) $(SIM)/.venv/bin/python scripts/precompute_demo.py --skip-pareto

# Full demo bundle: replays, 20-seed batches, NSGA-II study, Pareto replays, ablation (~10 min)
demo-full:
	PYTHONPATH=$(SIM) $(SIM)/.venv/bin/python scripts/precompute_demo.py

# Offline demo: snapshot API responses + study-area basemap tiles into apps/web/public
offline:
	PYTHONPATH=$(SIM) $(SIM)/.venv/bin/python scripts/export_demo_bundle.py
	$(SIM)/.venv/bin/python scripts/fetch_offline_tiles.py

# Check the Copilot provider/key/model from .env with one tool-calling request
copilot-check:
	set -a; [ -f .env ] && . ./.env; set +a; cd $(SIM) && $(UV) run python ../../scripts/check_copilot.py

# Pack runs/demo into the committed snapshot a fresh clone starts from
pack-demo:
	$(SIM)/.venv/bin/python scripts/pack_demo.py

# Verify every demo asset, an in-process API boot from the snapshot, and the running app
demo-check:
	$(SIM)/.venv/bin/python scripts/demo_check.py

# One-command start (same as README quick start)
docker-up:
	docker compose up --build
