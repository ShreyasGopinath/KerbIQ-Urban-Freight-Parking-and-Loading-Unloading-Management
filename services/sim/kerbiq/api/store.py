"""SQLite index and background ProcessPool execution for KerbIQ API."""

from __future__ import annotations

import json
import sqlite3
import uuid
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from kerbiq.config import SimParams
from kerbiq.engine.run import run_one
from kerbiq.engine.scenario import Scenario
from kerbiq.optimise.study import run_nsga2_study


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _execute_sim_job(
    root_str: str,
    run_id: str,
    scenario_dict: dict[str, Any],
    seeds: list[int],
    out_dir_str: str,
) -> dict[str, Any]:
    """Worker entrypoint executed in a separate process."""
    root = Path(root_str)
    proc = root / "services/sim/data/processed"
    if not (proc / "network.graphml").exists():
        proc = root / "data/processed"
    cal_path = root / "config/params.calibrated.yaml"
    params = SimParams.load(cal_path if cal_path.exists() else root / "config/params.yaml")
    sc = Scenario.model_validate(scenario_dict)
    out_dir = Path(out_dir_str)
    last_kpis: dict[str, Any] = {}
    for idx, s in enumerate(seeds):
        seed_dir = out_dir if idx == 0 and len(seeds) == 1 else (out_dir / f"seed_{s}")
        last_kpis = run_one(
            sc,
            params,
            s,
            proc / "network.graphml",
            proc / "kerb_inventory.geojson",
            proc / "deliveries.parquet",
            seed_dir,
        )
    return {"run_id": run_id, "kpis": last_kpis}


def _execute_opt_job(
    root_str: str,
    opt_id: str,
    n_trials: int,
    n_seeds: int,
    budget_cap_inr: float,
    sampler_seed: int,
    study_name: str,
    storage_path_str: str,
    out_pareto_str: str,
) -> dict[str, Any]:
    """Worker entrypoint for NSGA-II study."""
    root = Path(root_str)
    res = run_nsga2_study(
        root,
        n_trials=n_trials,
        n_seeds=n_seeds,
        budget_cap_inr=budget_cap_inr,
        sampler_seed=sampler_seed,
        study_name=study_name,
        storage_path=Path(storage_path_str),
        out_pareto_path=Path(out_pareto_str),
        n_jobs=1,
    )
    return {"opt_id": opt_id, "n_pareto": res["n_pareto"]}


class RunStore:
    """SQLite-backed registry of runs and optimisation studies."""

    def __init__(self, root: Path, runs_dir: Path | None = None) -> None:
        self.root = root
        self.runs_dir = runs_dir or (root / "runs")
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.db_path = self.runs_dir / "kerbiq.db"
        self.pool = ProcessPoolExecutor(max_workers=2)
        self._init_db()

    def _conn(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_db(self) -> None:
        with self._conn() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS runs (
                    run_id TEXT PRIMARY KEY,
                    scenario_name TEXT NOT NULL,
                    status TEXT NOT NULL,
                    seeds_json TEXT NOT NULL,
                    out_dir TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    error TEXT
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS optimisations (
                    opt_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    n_trials INTEGER NOT NULL,
                    study_name TEXT NOT NULL,
                    storage_path TEXT NOT NULL,
                    out_path TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    error TEXT
                )
                """
            )

    def create_run(self, scenario: Scenario, seeds: list[int]) -> str:
        run_id = f"run_{uuid.uuid4().hex[:10]}"
        out_dir = self.runs_dir / run_id
        now = _now_iso()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (run_id, scenario.name, "queued", json.dumps(seeds), str(out_dir), now, now, None),
            )
        self.set_run_status(run_id, "running")
        fut = self.pool.submit(
            _execute_sim_job,
            str(self.root),
            run_id,
            scenario.model_dump(),
            seeds,
            str(out_dir),
        )
        fut.add_done_callback(lambda f: self._on_run_done(run_id, f))
        return run_id

    def _on_run_done(self, run_id: str, fut: Any) -> None:
        exc = fut.exception()
        if exc is not None:
            self.set_run_status(run_id, "failed", error=str(exc))
        else:
            self.set_run_status(run_id, "completed")

    def set_run_status(self, run_id: str, status: str, error: str | None = None) -> None:
        with self._conn() as conn:
            conn.execute(
                "UPDATE runs SET status = ?, updated_at = ?, error = ? WHERE run_id = ?",
                (status, _now_iso(), error, run_id),
            )

    def list_runs(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM runs ORDER BY created_at DESC"
            ).fetchall()
        return [dict(r) for r in rows]

    def get_run(self, run_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM runs WHERE run_id = ?", (run_id,)).fetchone()
        return dict(row) if row is not None else None

    def register_existing_run(
        self, run_id: str, scenario_name: str, seeds: list[int], out_dir: Path
    ) -> None:
        now = _now_iso()
        with self._conn() as conn:
            conn.execute(
                "INSERT OR REPLACE INTO runs VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    run_id,
                    scenario_name,
                    "completed",
                    json.dumps(seeds),
                    str(out_dir),
                    now,
                    now,
                    None,
                ),
            )

    def create_optimisation(
        self,
        n_trials: int,
        n_seeds: int,
        budget_cap_inr: float,
        sampler_seed: int,
        study_name: str | None = None,
    ) -> str:
        opt_id = f"opt_{uuid.uuid4().hex[:10]}"
        sname = study_name or opt_id
        opt_dir = self.runs_dir / opt_id
        opt_dir.mkdir(parents=True, exist_ok=True)
        storage_path = opt_dir / "study.db"
        out_path = opt_dir / "pareto_front.json"
        now = _now_iso()
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO optimisations VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    opt_id,
                    "running",
                    n_trials,
                    sname,
                    str(storage_path),
                    str(out_path),
                    now,
                    now,
                    None,
                ),
            )
        fut = self.pool.submit(
            _execute_opt_job,
            str(self.root),
            opt_id,
            n_trials,
            n_seeds,
            budget_cap_inr,
            sampler_seed,
            sname,
            str(storage_path),
            str(out_path),
        )
        fut.add_done_callback(lambda f: self._on_opt_done(opt_id, f))
        return opt_id

    def _on_opt_done(self, opt_id: str, fut: Any) -> None:
        exc = fut.exception()
        status = "failed" if exc is not None else "completed"
        err = str(exc) if exc is not None else None
        with self._conn() as conn:
            conn.execute(
                "UPDATE optimisations SET status = ?, updated_at = ?, error = ? WHERE opt_id = ?",
                (status, _now_iso(), err, opt_id),
            )

    def get_optimisation(self, opt_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM optimisations WHERE opt_id = ?", (opt_id,)
            ).fetchone()
        return dict(row) if row is not None else None

    def seed_dirs(self, run_id: str) -> list[tuple[int, Path]]:
        """(seed, output dir) for each seed of a run, in seed order."""
        row = self.get_run(run_id)
        if row is None:
            return []
        seeds = json.loads(row["seeds_json"])
        out = Path(row["out_dir"])
        if len(seeds) == 1:
            return [(int(seeds[0]), out)]
        return [(int(s), out / f"seed_{s}") for s in seeds]

    def seeds_done(self, run_id: str) -> int:
        """Seeds whose outputs are written (progress of a running batch)."""
        return sum(1 for _, d in self.seed_dirs(run_id) if (d / "kpis.json").exists())

    def shutdown(self) -> None:
        self.pool.shutdown(wait=False)
