"""End-to-end validation pipeline: calibrate -> sensitivity -> 20-seed batch -> figures."""

from __future__ import annotations

from pathlib import Path

from kerbiq.optimise.batch import run_batch
from kerbiq.optimise.calibrate import run_calibration
from kerbiq.optimise.figures import generate_all_figures
from kerbiq.optimise.runner import load_assets
from kerbiq.optimise.sensitivity import run_sensitivity


def main() -> None:
    root = Path(__file__).resolve().parents[4]
    assets = load_assets(root)

    print("1/4 Running calibration...")
    _cal, _loss, fit_df = run_calibration(root, n_trials=25, seeds=(1, 2), assets=assets)
    print(fit_df.to_string(index=False))

    print("\n2/4 Running OAT + LHS sensitivity...")
    _oat, corr_df = run_sensitivity(root, seeds=(1, 2), lhs_samples=24, assets=assets)
    print(corr_df.to_string(index=False))

    print("\n3/4 Running 20-seed batch across 8 scenarios...")
    _runs, sum_df, _paired = run_batch(root, n_seeds=20)
    print(
        sum_df[["scenario", "compliance_rate_mean", "dp_minutes_total_mean", "co2_kg_mean"]]
        .to_string(index=False)
    )

    print("\n4/4 Generating publication figures...")
    paths = generate_all_figures(root, assets=assets)
    for p in paths:
        print(f"  {p}")


if __name__ == "__main__":
    main()
