"""Precompute the offline demo bundle.

Stages (all by default; select with --stages):
  runs      six demo scenarios, seed 1 (replay)                -> demo_<name>
  batches   the same six scenarios over seeds 1..20 (CIs)      -> demo_batch_<name>
  pareto    NSGA-II study (80 trials x 3 seeds) + Pareto front -> pareto_front.json
  replays   one replay run (seed 1) per Pareto policy          -> demo_pareto_<trial>
  ablation  exact Shapley attribution of combined_example      -> ablation.json

Usage:
    PYTHONPATH=services/sim services/sim/.venv/bin/python scripts/precompute_demo.py \
        [--stages runs,batches,pareto,replays,ablation] [--skip-pareto]

``--skip-pareto`` (kept for `make demo`) means --stages runs.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import yaml

sys.path.insert(0, str(Path(__file__).parent.parent / "services" / "sim"))

from kerbiq.api.store import RunStore
from kerbiq.config import SimParams
from kerbiq.engine.run import run_one
from kerbiq.engine.scenario import Scenario
from kerbiq.optimise.ablation import run_ablation
from kerbiq.optimise.study import run_nsga2_study

DEMO_SCENARIOS = [
    "baseline",
    "static_zones",
    "reservation",
    "offpeak",
    "hub_cargobike",
    "combined_example",
]
BATCH_SEEDS = list(range(1, 21))
ALL_STAGES = ["runs", "batches", "pareto", "replays", "ablation"]
WORKERS = 4


def _params(root: Path) -> SimParams:
    cal = root / "config/params.calibrated.yaml"
    return SimParams.load(cal if cal.exists() else root / "config/params.yaml")


def _run_job(args: tuple[str, dict[str, Any], int, str]) -> str:
    """Worker: simulate one scenario/seed into out_dir (one process per job)."""
    root_str, sc_dict, seed, out_dir = args
    root = Path(root_str)
    proc = root / "services/sim/data/processed"
    run_one(
        Scenario.model_validate(sc_dict), _params(root), seed,
        proc / "network.graphml", proc / "kerb_inventory.geojson", proc / "deliveries.parquet",
        Path(out_dir),
    )
    return out_dir


def _simulate(root: Path, jobs: list[tuple[str, dict[str, Any], int, str]]) -> None:
    with ProcessPoolExecutor(max_workers=WORKERS) as ex:
        for _ in ex.map(_run_job, jobs):
            pass


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--skip-pareto", action="store_true", help="same as --stages runs")
    ap.add_argument("--stages", default=",".join(ALL_STAGES))
    a = ap.parse_args()
    stages = ["runs"] if a.skip_pareto else [s.strip() for s in a.stages.split(",") if s.strip()]
    unknown = set(stages) - set(ALL_STAGES)
    if unknown:
        raise SystemExit(f"unknown stages: {sorted(unknown)}")

    root = Path(__file__).resolve().parents[1]
    demo_dir = root / "runs/demo"
    demo_dir.mkdir(parents=True, exist_ok=True)
    store = RunStore(root)
    t_all = time.perf_counter()
    try:
        scenarios = {n: Scenario.load(root / "scenarios" / f"{n}.yaml") for n in DEMO_SCENARIOS}

        if "runs" in stages:
            jobs = [(str(root), sc.model_dump(), 1, str(demo_dir / n)) for n, sc in scenarios.items()]
            _simulate(root, jobs)
            for n in DEMO_SCENARIOS:
                store.register_existing_run(f"demo_{n}", n, [1], demo_dir / n)
            print(f"runs: {len(jobs)} scenario replays")

        if "batches" in stages:
            jobs = [
                (str(root), sc.model_dump(), s, str(demo_dir / "batches" / n / f"seed_{s}"))
                for n, sc in scenarios.items() for s in BATCH_SEEDS
            ]
            _simulate(root, jobs)
            for n in DEMO_SCENARIOS:
                store.register_existing_run(f"demo_batch_{n}", n, BATCH_SEEDS, demo_dir / "batches" / n)
            print(f"batches: {len(jobs)} runs ({len(BATCH_SEEDS)} seeds x {len(scenarios)})")

        if "pareto" in stages:
            (demo_dir / "demo_optuna.db").unlink(missing_ok=True)
            t0 = time.perf_counter()
            res = run_nsga2_study(
                root, n_trials=80, n_seeds=3, budget_cap_inr=20000.0, sampler_seed=42,
                study_name="demo_nsga2", storage_path=demo_dir / "demo_optuna.db",
                out_pareto_path=demo_dir / "pareto_front.json", n_jobs=2, params=_params(root),
            )
            print(f"pareto: {res['n_pareto']} non-dominated of {res['n_trials_total']} trials "
                  f"in {time.perf_counter() - t0:.0f}s")

        if "replays" in stages:
            front = json.loads((demo_dir / "pareto_front.json").read_text())
            jobs = []
            for p in front["pareto_front"]:
                sc = Scenario.model_validate(yaml.safe_load(p["scenario_yaml"]))
                jobs.append((str(root), sc.model_dump(), 1, str(demo_dir / "pareto" / f"trial_{p['trial']}")))
            _simulate(root, jobs)
            for p in front["pareto_front"]:
                store.register_existing_run(
                    f"demo_pareto_{p['trial']}", f"pareto_trial_{p['trial']}", [1],
                    demo_dir / "pareto" / f"trial_{p['trial']}",
                )
            print(f"replays: {len(jobs)} Pareto policies")

        if "ablation" in stages:
            t0 = time.perf_counter()
            res_ab = run_ablation(root, scenarios["combined_example"], BATCH_SEEDS, workers=WORKERS)
            (demo_dir / "ablation.json").write_text(json.dumps(res_ab, indent=2))
            print(f"ablation: {len(res_ab['subsets'])} subsets x {len(BATCH_SEEDS)} seeds "
                  f"in {time.perf_counter() - t0:.0f}s")
    finally:
        store.shutdown()
    print(f"done in {time.perf_counter() - t_all:.0f}s")


if __name__ == "__main__":
    main()
