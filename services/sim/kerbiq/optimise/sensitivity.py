"""One-at-a-time (OAT) and Latin-Hypercube (LHS) sensitivity analysis."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
from scipy.stats import qmc, spearmanr

from kerbiq.config import SimParams
from kerbiq.engine.scenario import PolicySpec, Scenario
from kerbiq.optimise.runner import SimAssets, load_assets, run_in_memory


def run_sensitivity(
    root: Path,
    *,
    seeds: tuple[int, ...] = (1, 2),
    lhs_samples: int = 24,
    assets: SimAssets | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Run OAT and LHS sensitivity sweeps and save CSVs to docs/tables/."""
    assets = assets or load_assets(root)
    cal_path = root / "config/params.calibrated.yaml"
    params = SimParams.load(cal_path if cal_path.exists() else root / "config/params.yaml")
    base_sc = Scenario.load(root / "scenarios/baseline.yaml")

    def _eval(sc: Scenario, p: SimParams, d_scale: float = 1.0) -> dict[str, float]:
        ks = [run_in_memory(assets, sc, p, s, demand_scale=d_scale)[0] for s in seeds]
        return {
            "compliance_rate": float(np.mean([k["compliance_rate"] for k in ks])),
            "dp_minutes_total": float(np.mean([k["dp_minutes_total"] for k in ks])),
            "mean_delay_s": float(np.mean([k["mean_delay_s"] for k in ks])),
            "co2_kg": float(np.mean([k["co2_kg"] for k in ks])),
        }

    ref = _eval(base_sc, params, 1.0)
    oat_specs: list[tuple[str, str, Scenario, SimParams, float]] = [
        ("demand_scale", "low (0.75)", base_sc, params, 0.75),
        ("demand_scale", "high (1.25)", base_sc, params, 1.25),
        (
            "fine_prob_per_min",
            "low (0.001)",
            base_sc,
            params.model_copy(
                update={
                    "enforcement": params.enforcement.model_copy(
                        update={"fine_probability_per_min": 0.001}
                    )
                }
            ),
            1.0,
        ),
        (
            "fine_prob_per_min",
            "high (0.025)",
            base_sc,
            params.model_copy(
                update={
                    "enforcement": params.enforcement.model_copy(
                        update={"fine_probability_per_min": 0.025}
                    )
                }
            ),
            1.0,
        ),
        (
            "fine_amount_inr",
            "low (250)",
            base_sc,
            params.model_copy(
                update={
                    "enforcement": params.enforcement.model_copy(update={"fine_amount_inr": 250.0})
                }
            ),
            1.0,
        ),
        (
            "fine_amount_inr",
            "high (1000)",
            base_sc,
            params.model_copy(
                update={
                    "enforcement": params.enforcement.model_copy(
                        update={"fine_amount_inr": 1000.0}
                    )
                }
            ),
            1.0,
        ),
        (
            "walk_radius_m",
            "low (75)",
            base_sc,
            params.model_copy(
                update={"choice": params.choice.model_copy(update={"walk_radius_m": 75.0})}
            ),
            1.0,
        ),
        (
            "walk_radius_m",
            "high (250)",
            base_sc,
            params.model_copy(
                update={"choice": params.choice.model_copy(update={"walk_radius_m": 250.0})}
            ),
            1.0,
        ),
        (
            "adoption_rate",
            "low (0.0)",
            Scenario(
                name="res_0",
                policies=[PolicySpec(type="reservation", params={"adoption_rate": 0.0})],
            ),
            params,
            1.0,
        ),
        (
            "adoption_rate",
            "high (1.0)",
            Scenario(
                name="res_1",
                policies=[PolicySpec(type="reservation", params={"adoption_rate": 1.0})],
            ),
            params,
            1.0,
        ),
    ]

    oat_rows: list[dict[str, Any]] = []
    for pname, level, sc, p, ds in oat_specs:
        res = _eval(sc, p, ds)
        oat_rows.append({
            "parameter": pname,
            "level": level,
            "compliance_rate": res["compliance_rate"],
            "dp_minutes_total": res["dp_minutes_total"],
            "mean_delay_s": res["mean_delay_s"],
            "co2_kg": res["co2_kg"],
            "delta_compliance": res["compliance_rate"] - ref["compliance_rate"],
            "delta_dp_minutes": res["dp_minutes_total"] - ref["dp_minutes_total"],
        })
    oat_df = pd.DataFrame(oat_rows)

    # LHS over the 5 parameters
    sampler = qmc.LatinHypercube(d=5, seed=42)
    u = sampler.random(n=lhs_samples)
    l_bounds = [0.75, 0.001, 250.0, 75.0, 0.0]
    u_bounds = [1.25, 0.025, 1000.0, 250.0, 1.0]
    scaled = qmc.scale(u, l_bounds, u_bounds)

    lhs_rows: list[dict[str, float]] = []
    for row in scaled:
        d_scale, f_prob, f_amt, w_rad, adopt = (float(x) for x in row)
        p_i = params.model_copy(
            update={
                "enforcement": params.enforcement.model_copy(
                    update={
                        "fine_probability_per_min": f_prob,
                        "fine_amount_inr": f_amt,
                    }
                ),
                "choice": params.choice.model_copy(update={"walk_radius_m": w_rad}),
            }
        )
        sc_i = Scenario(
            name="lhs",
            policies=[PolicySpec(type="reservation", params={"adoption_rate": adopt})],
        )
        res = _eval(sc_i, p_i, d_scale)
        lhs_rows.append({
            "demand_scale": d_scale,
            "fine_prob_per_min": f_prob,
            "fine_amount_inr": f_amt,
            "walk_radius_m": w_rad,
            "adoption_rate": adopt,
            **res,
        })
    lhs_df = pd.DataFrame(lhs_rows)

    # Spearman rank correlations
    corr_rows: list[dict[str, Any]] = []
    pnames = [
        "demand_scale",
        "fine_prob_per_min",
        "fine_amount_inr",
        "walk_radius_m",
        "adoption_rate",
    ]
    for pname in pnames:
        rho_comp, _ = spearmanr(lhs_df[pname], lhs_df["compliance_rate"])
        rho_dp, _ = spearmanr(lhs_df[pname], lhs_df["dp_minutes_total"])
        rho_delay, _ = spearmanr(lhs_df[pname], lhs_df["mean_delay_s"])
        corr_rows.append({
            "parameter": pname,
            "spearman_compliance": float(rho_comp),
            "spearman_dp_minutes": float(rho_dp),
            "spearman_delay_s": float(rho_delay),
        })
    corr_df = pd.DataFrame(corr_rows)

    tables_dir = root / "docs/tables"
    tables_dir.mkdir(parents=True, exist_ok=True)
    oat_df.to_csv(tables_dir / "sensitivity_oat.csv", index=False)
    lhs_df.to_csv(tables_dir / "sensitivity_lhs_samples.csv", index=False)
    corr_df.to_csv(tables_dir / "sensitivity_lhs.csv", index=False)
    return oat_df, corr_df


if __name__ == "__main__":
    _root = Path(__file__).resolve().parents[4]
    _oat, _corr = run_sensitivity(_root)
    print(_corr.to_string(index=False))
