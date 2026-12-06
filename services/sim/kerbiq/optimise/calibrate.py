"""Optuna calibration of choice, patience, and blockage parameters.

Checks for ``data/processed/field_counts.parquet``; if absent, calibrates to
documented Indian urban commercial-corridor literature targets.
Saves fitted parameters to ``config/params.calibrated.yaml`` and logs loss
history and fit comparison tables under ``docs/tables/``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import optuna
import pandas as pd
import yaml

from kerbiq.config import SimParams
from kerbiq.engine.scenario import Scenario
from kerbiq.optimise.runner import SimAssets, load_assets, run_in_memory

# Literature targets when field_counts.parquet is absent:
# - Illegal-stop share ~ 0.35 (65% legal compliance under baseline sparse enforcement)
# - Corridor speed ~ 20.0 km/h (typical mixed-traffic Bengaluru commercial street)
# - Median dwell_s targets (s) are tracked as reference diagnostics
LITERATURE_TARGETS: dict[str, float] = {
    "illegal_stop_share": 0.35,
    "corridor_speed_kmh": 20.0,
}


def load_targets(root: Path) -> tuple[dict[str, float], str]:
    """Load calibration targets from field_counts.parquet if present, else literature."""
    fc_path = root / "data/processed/field_counts.parquet"
    if not fc_path.exists():
        fc_path = root / "services/sim/data/processed/field_counts.parquet"
    if fc_path.exists():
        df = pd.read_parquet(fc_path)
        targets: dict[str, float] = {}
        if "illegal_stop_share" in df.columns:
            targets["illegal_stop_share"] = float(df["illegal_stop_share"].mean())
        if "corridor_speed_kmh" in df.columns:
            targets["corridor_speed_kmh"] = float(df["corridor_speed_kmh"].mean())
        if targets:
            return targets, f"field_counts.parquet ({fc_path})"
    return dict(LITERATURE_TARGETS), "literature_targets"


def _apply_trial_params(
    base: SimParams,
    walk_time_coeff: float,
    double_park_coeff: float,
    footpath_park_coeff: float,
    patience_s: float,
    blockage_scale: float,
) -> SimParams:
    scaled_dp = {
        cls: min(1.0, max(0.0, val * blockage_scale))
        for cls, val in base.congestion.double_park_blockage_factor.items()
    }
    return base.model_copy(
        update={
            "choice": base.choice.model_copy(
                update={
                    "walk_time_coeff": walk_time_coeff,
                    "double_park_coeff": double_park_coeff,
                    "footpath_park_coeff": footpath_park_coeff,
                    "patience_s": patience_s,
                }
            ),
            "congestion": base.congestion.model_copy(
                update={"double_park_blockage_factor": scaled_dp}
            ),
        }
    )


def run_calibration(
    root: Path,
    *,
    n_trials: int = 25,
    seeds: tuple[int, ...] = (1, 2),
    assets: SimAssets | None = None,
) -> tuple[SimParams, pd.DataFrame, pd.DataFrame]:
    """Run Optuna TPE calibration and save params.calibrated.yaml + tables."""
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    assets = assets or load_assets(root)
    base_params = SimParams.load(root / "config/params.yaml")
    scenario = Scenario.load(root / "scenarios/baseline.yaml")
    targets, source_label = load_targets(root)

    loss_rows: list[dict[str, Any]] = []

    def objective(trial: optuna.Trial) -> float:
        walk_c = trial.suggest_float("walk_time_coeff", -0.10, -0.005)
        dp_c = trial.suggest_float("double_park_coeff", -3.5, -0.2)
        fp_c = trial.suggest_float("footpath_park_coeff", -4.5, -0.5)
        patience = trial.suggest_float("patience_s", 60.0, 600.0)
        blk_scale = trial.suggest_float("blockage_scale", 0.5, 1.5)

        p = _apply_trial_params(base_params, walk_c, dp_c, fp_c, patience, blk_scale)
        illegal_shares: list[float] = []
        speeds: list[float] = []
        for s in seeds:
            kpis, _ = run_in_memory(assets, scenario, p, s)
            illegal_shares.append(1.0 - float(kpis["compliance_rate"]))
            speeds.append(float(kpis["corridor_speed_kmh"]))

        mean_illegal = float(np.mean(illegal_shares))
        mean_speed = float(np.mean(speeds))

        # Normalised squared error
        err_illegal = ((mean_illegal - targets["illegal_stop_share"]) / 0.10) ** 2
        err_speed = ((mean_speed - targets["corridor_speed_kmh"]) / 2.0) ** 2
        loss = err_illegal + 0.25 * err_speed

        loss_rows.append({
            "trial": trial.number,
            "loss": loss,
            "illegal_stop_share": mean_illegal,
            "corridor_speed_kmh": mean_speed,
            "walk_time_coeff": walk_c,
            "double_park_coeff": dp_c,
            "footpath_park_coeff": fp_c,
            "patience_s": patience,
            "blockage_scale": blk_scale,
        })
        return loss

    study = optuna.create_study(
        direction="minimize",
        sampler=optuna.samplers.TPESampler(seed=42),
    )
    study.optimize(objective, n_trials=n_trials)

    best = study.best_params
    calibrated = _apply_trial_params(
        base_params,
        best["walk_time_coeff"],
        best["double_park_coeff"],
        best["footpath_park_coeff"],
        best["patience_s"],
        best["blockage_scale"],
    )

    # Save calibrated YAML
    out_yaml = root / "config/params.calibrated.yaml"
    with open(out_yaml, "w") as fh:
        yaml.safe_dump(calibrated.model_dump(), fh, sort_keys=False)

    # Evaluate baseline vs calibrated across seeds for fit table
    base_kpis = [run_in_memory(assets, scenario, base_params, s)[0] for s in seeds]
    cal_kpis = [run_in_memory(assets, scenario, calibrated, s)[0] for s in seeds]

    fit_df = pd.DataFrame([
        {
            "metric": "illegal_stop_share",
            "source": source_label,
            "target": targets["illegal_stop_share"],
            "baseline": float(np.mean([1.0 - k["compliance_rate"] for k in base_kpis])),
            "calibrated": float(np.mean([1.0 - k["compliance_rate"] for k in cal_kpis])),
        },
        {
            "metric": "corridor_speed_kmh",
            "source": source_label,
            "target": targets["corridor_speed_kmh"],
            "baseline": float(np.mean([k["corridor_speed_kmh"] for k in base_kpis])),
            "calibrated": float(np.mean([k["corridor_speed_kmh"] for k in cal_kpis])),
        },
        {
            "metric": "dp_minutes_total",
            "source": "diagnostic",
            "target": float("nan"),
            "baseline": float(np.mean([k["dp_minutes_total"] for k in base_kpis])),
            "calibrated": float(np.mean([k["dp_minutes_total"] for k in cal_kpis])),
        },
    ])

    tables_dir = root / "docs/tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    loss_df = pd.DataFrame(loss_rows)
    loss_df.to_csv(tables_dir / "calibration_loss_history.csv", index=False)
    fit_df.to_csv(tables_dir / "calibration_fit.csv", index=False)
    return calibrated, loss_df, fit_df


if __name__ == "__main__":
    _root = Path(__file__).resolve().parents[4]
    _cal, _loss, _fit = run_calibration(_root)
    print(_fit.to_string(index=False))
