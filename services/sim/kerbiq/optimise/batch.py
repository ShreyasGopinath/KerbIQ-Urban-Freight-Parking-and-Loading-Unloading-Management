"""Parallel 20-seed batch runner across all scenarios with 95% CIs and paired tests."""

from __future__ import annotations

from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import ttest_rel

from kerbiq.config import SimParams
from kerbiq.engine.scenario import Scenario
from kerbiq.optimise.runner import SimAssets, load_assets, run_in_memory

SCENARIOS = [
    "baseline",
    "static_zones",
    "flex_zones",
    "reservation",
    "dynamic_pricing",
    "offpeak",
    "hub_cargobike",
    "combined_example",
]

KPI_COLS = [
    "n_vehicles_served",
    "compliance_rate",
    "dp_minutes_total",
    "mean_delay_s",
    "corridor_speed_kmh",
    "co2_kg",
    "veh_hours_lost",
    "fines_inr",
]

_WORKER_ASSETS: SimAssets | None = None
_WORKER_PARAMS: SimParams | None = None


def _init_worker(root_str: str, params_path_str: str) -> None:
    global _WORKER_ASSETS, _WORKER_PARAMS
    _WORKER_ASSETS = load_assets(Path(root_str))
    _WORKER_PARAMS = SimParams.load(Path(params_path_str))


def _run_task(task: tuple[str, str, int]) -> dict[str, Any]:
    name, sc_path_str, seed = task
    assert _WORKER_ASSETS is not None and _WORKER_PARAMS is not None
    sc = Scenario.load(Path(sc_path_str))
    kpis, _ = run_in_memory(_WORKER_ASSETS, sc, _WORKER_PARAMS, seed)
    row: dict[str, Any] = {"scenario": name, "seed": seed}
    for col in KPI_COLS:
        row[col] = float(kpis[col])
    return row


def run_batch(
    root: Path,
    *,
    n_seeds: int = 20,
    max_workers: int | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Run all 8 scenarios for ``n_seeds`` in parallel and save CSV/Parquet tables."""
    cal_path = root / "config/params.calibrated.yaml"
    params_path = cal_path if cal_path.exists() else root / "config/params.yaml"
    seeds = list(range(1, n_seeds + 1))

    tasks = [
        (name, str(root / "scenarios" / f"{name}.yaml"), seed)
        for name in SCENARIOS
        for seed in seeds
    ]

    with ProcessPoolExecutor(
        max_workers=max_workers,
        initializer=_init_worker,
        initargs=(str(root), str(params_path)),
    ) as pool:
        rows = list(pool.map(_run_task, tasks))

    runs_df = pd.DataFrame(rows)

    # Summary: mean, std, 95% CI
    sum_rows: list[dict[str, Any]] = []
    for name in SCENARIOS:
        sub = runs_df[runs_df["scenario"] == name]
        row: dict[str, Any] = {"scenario": name, "n_seeds": len(sub)}
        for col in KPI_COLS:
            vals = sub[col].to_numpy(dtype=float)
            mean = float(vals.mean())
            std = float(vals.std(ddof=1)) if len(vals) > 1 else 0.0
            ci95 = 1.96 * std / max(np.sqrt(len(vals)), 1.0)
            row[f"{col}_mean"] = mean
            row[f"{col}_std"] = std
            row[f"{col}_ci95"] = float(ci95)
        sum_rows.append(row)
    summary_df = pd.DataFrame(sum_rows)

    # Paired differences vs baseline
    base_sub = runs_df[runs_df["scenario"] == "baseline"].sort_values("seed")
    paired_rows: list[dict[str, Any]] = []
    for name in SCENARIOS:
        if name == "baseline":
            continue
        sub = runs_df[runs_df["scenario"] == name].sort_values("seed")
        for col in ["compliance_rate", "dp_minutes_total", "mean_delay_s", "co2_kg"]:
            diff = sub[col].to_numpy(dtype=float) - base_sub[col].to_numpy(dtype=float)
            mean_d = float(diff.mean())
            std_d = float(diff.std(ddof=1)) if len(diff) > 1 else 0.0
            ci_d = 1.96 * std_d / max(np.sqrt(len(diff)), 1.0)
            if std_d > 1e-12:
                _t, p_val = ttest_rel(sub[col], base_sub[col])
                p_float = float(p_val)
            else:
                p_float = 1.0
            paired_rows.append({
                "scenario": name,
                "kpi": col,
                "mean_diff_vs_baseline": mean_d,
                "ci95_diff": float(ci_d),
                "p_value": p_float,
            })
    paired_df = pd.DataFrame(paired_rows)

    tables_dir = root / "docs/tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    runs_df.to_parquet(tables_dir / "batch_runs.parquet", index=False)
    summary_df.to_csv(tables_dir / "batch_summary.csv", index=False)
    paired_df.to_csv(tables_dir / "batch_paired_vs_baseline.csv", index=False)
    return runs_df, summary_df, paired_df


if __name__ == "__main__":
    _root = Path(__file__).resolve().parents[4]
    _runs, _sum, _paired = run_batch(_root, n_seeds=20)
    cols = ["scenario", "compliance_rate_mean", "dp_minutes_total_mean", "co2_kg_mean"]
    print(_sum[cols].to_string(index=False))
