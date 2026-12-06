"""Optuna NSGA-II multi-objective policy optimiser for KerbIQ.

Searches over composable policy parameters subject to an infrastructure and
enforcement budget cap, evaluates each trial across >= 3 seeds, persists the
study to SQLite for resumability, and exports the non-dominated Pareto front
with full scenario YAML per point.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import numpy as np
import optuna
import yaml

from kerbiq.config import EconomicsParams, SimParams
from kerbiq.engine.costs import programme_cost
from kerbiq.engine.enforcement import EnforcementOverride
from kerbiq.engine.scenario import PolicySpec, Scenario
from kerbiq.optimise.runner import SimAssets, load_assets, run_in_memory

OBJECTIVE_NAMES = [
    "mean_delay_s",
    "co2_kg",
    "dp_minutes_total",
    "neg_net_city_benefit_inr",
    "equity_gini_dwell",
]


def _trial_to_scenario(
    trial_params: dict[str, Any],
    trial_number: int,
    econ: EconomicsParams | None = None,
) -> tuple[Scenario, float, float]:
    """Build a composable Scenario and its (infra_cost, enforcement_cost) in INR/day.

    Costs come from ``programme_cost`` (params.economics.programme_costs).
    """
    policies: list[PolicySpec] = []

    n_static = int(trial_params["n_static_bays"])
    if n_static > 0:
        policies.append(
            PolicySpec(
                type="static_zones",
                params={
                    "n_bays": n_static,
                    "selection_rule": str(trial_params["selection_rule"]),
                },
            )
        )

    flex_start_h = int(trial_params["flex_start_h"])
    flex_end_h = int(trial_params["flex_end_h"])
    if flex_end_h > flex_start_h:
        policies.append(
            PolicySpec(
                type="flex_zones",
                params={
                    "n_bays": 25,
                    "windows": [
                        {
                            "start_s": float(flex_start_h * 3600),
                            "end_s": float(flex_end_h * 3600),
                            "allowed_classes": ["goods3w", "lcv", "mcv", "cargobike"],
                            "price_per_hour": 0.0,
                            "active": True,
                        }
                    ],
                },
            )
        )

    dyn_min = float(trial_params["dyn_min_price"])
    dyn_max = max(dyn_min + 10.0, float(trial_params["dyn_max_price"]))
    policies.append(
        PolicySpec(
            type="dynamic_pricing",
            params={
                "interval_s": 900,
                "min_price_inr": dyn_min,
                "max_price_inr": dyn_max,
                "step_inr": 10.0,
                "target_occ_low": 0.40,
                "target_occ_high": float(trial_params["target_occ_high"]),
                "initial_price_inr": dyn_min,
            },
        )
    )

    res_adopt = float(trial_params["reservation_adoption"])
    if res_adopt > 0.01:
        policies.append(
            PolicySpec(
                type="reservation",
                params={"adoption_rate": res_adopt, "no_show_prob": 0.10},
            )
        )

    off_shift = float(trial_params["offpeak_shift"])
    off_disc = float(trial_params["offpeak_discount"])
    if off_shift > 0.01:
        policies.append(
            PolicySpec(
                type="offpeak",
                params={
                    "shift_fraction": off_shift,
                    "discount_windows": [
                        {"start_s": 21600.0, "end_s": 32400.0, "discount_inr_per_hr": off_disc},
                        {"start_s": 57600.0, "end_s": 64800.0, "discount_inr_per_hr": off_disc},
                    ],
                },
            )
        )

    hub_share = float(trial_params["hub_share"])
    if hub_share > 0.01:
        policies.append(
            PolicySpec(
                type="micro_hub",
                params={"consolidation_share": hub_share, "last_mile_class": "cargobike"},
            )
        )

    enf_scale = float(trial_params["enforcement_scale"])
    n_patrols = max(1, int(round(enf_scale))) if enf_scale > 1.2 else 0
    enf = EnforcementOverride(
        intensity_scale=enf_scale,
        n_patrol_units=n_patrols,
        force_depart_on_fine=enf_scale >= 2.5,
    )

    sc = Scenario(
        name=f"opt_trial_{trial_number}",
        description=f"NSGA-II policy candidate #{trial_number}",
        policies=policies,
        enforcement=enf,
    )
    costs = programme_cost(sc, econ or EconomicsParams())
    return sc, costs["total"] - costs["enforcement"], costs["enforcement"]


def _constraints_func(trial: optuna.trial.FrozenTrial) -> tuple[float]:
    return (float(trial.user_attrs.get("budget_violation_inr", 0.0)),)


def run_nsga2_study(
    root: Path,
    *,
    n_trials: int = 80,
    n_seeds: int = 3,
    budget_cap_inr: float = 15000.0,
    sampler_seed: int = 42,
    study_name: str = "kerbiq_nsga2",
    storage_path: Path | None = None,
    out_pareto_path: Path | None = None,
    n_jobs: int = 1,
    assets: SimAssets | None = None,
    params: SimParams | None = None,
    progress_cb: Any | None = None,
) -> dict[str, Any]:
    """Run (or resume) an NSGA-II study and export the Pareto front JSON."""
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    assets = assets or load_assets(root)
    if params is None:
        cal_path = root / "config/params.calibrated.yaml"
        params = SimParams.load(cal_path if cal_path.exists() else root / "config/params.yaml")

    storage_path = storage_path or (root / "runs/optuna_studies.db")
    storage_path.parent.mkdir(parents=True, exist_ok=True)
    storage_url = f"sqlite:///{storage_path}"

    out_pareto_path = out_pareto_path or (root / "runs/pareto_front.json")
    out_pareto_path.parent.mkdir(parents=True, exist_ok=True)

    sampler = optuna.samplers.NSGAIISampler(
        seed=sampler_seed,
        constraints_func=_constraints_func,
    )
    study = optuna.create_study(
        study_name=study_name,
        storage=storage_url,
        load_if_exists=True,
        directions=["minimize"] * 5,
        sampler=sampler,
    )

    seeds = list(range(1, max(3, n_seeds) + 1))

    def objective(trial: optuna.Trial) -> tuple[float, float, float, float, float]:
        t_params = {
            "n_static_bays": trial.suggest_int("n_static_bays", 0, 60),
            "selection_rule": trial.suggest_categorical(
                "selection_rule", ["highest_demand", "illegal_first"]
            ),
            "flex_start_h": trial.suggest_int("flex_start_h", 6, 10),
            "flex_end_h": trial.suggest_int("flex_end_h", 12, 18),
            "dyn_min_price": trial.suggest_float("dyn_min_price", 0.0, 30.0),
            "dyn_max_price": trial.suggest_float("dyn_max_price", 40.0, 120.0),
            "target_occ_high": trial.suggest_float("target_occ_high", 0.55, 0.90),
            "reservation_adoption": trial.suggest_float("reservation_adoption", 0.0, 0.80),
            "offpeak_shift": trial.suggest_float("offpeak_shift", 0.0, 0.50),
            "offpeak_discount": trial.suggest_float("offpeak_discount", 10.0, 50.0),
            "enforcement_scale": trial.suggest_float("enforcement_scale", 0.5, 4.0),
            "hub_share": trial.suggest_float("hub_share", 0.0, 0.60),
        }
        sc, infra_cost, enf_cost = _trial_to_scenario(t_params, trial.number, params.economics)
        total_cost = infra_cost + enf_cost
        violation = total_cost - budget_cap_inr

        delays, co2s, dps, benefits, equs, comps, revs = [], [], [], [], [], [], []
        for s in seeds:
            kpis, _ = run_in_memory(assets, sc, params, s)
            delays.append(float(kpis["mean_delay_s"]))
            co2s.append(float(kpis["co2_kg"]))
            dps.append(float(kpis["dp_minutes_total"]))
            comps.append(float(kpis["compliance_rate"]))
            equs.append(float(kpis["equity_gini_dwell"]))
            revs.append(float(kpis["revenue_inr"]))

            rev = float(kpis["revenue_inr"]) + float(kpis["fines_inr"])
            delay_cost = float(kpis["veh_hours_lost"]) * params.economics.driver_vot_inr_per_hr
            net_benefit = rev - total_cost - delay_cost
            benefits.append(net_benefit)

        trial.set_user_attr("budget_violation_inr", violation)
        trial.set_user_attr("total_cost_inr", total_cost)
        trial.set_user_attr("compliance_rate", float(np.mean(comps)))
        # Kerb revenue alone (net benefit also counts fines, costs and delay).
        trial.set_user_attr("revenue_inr", float(np.mean(revs)))
        trial.set_user_attr("scenario_yaml", yaml.safe_dump(sc.model_dump(), sort_keys=False))

        res = (
            float(np.mean(delays)),
            float(np.mean(co2s)),
            float(np.mean(dps)),
            -float(np.mean(benefits)),
            float(np.mean(equs)),
        )
        if progress_cb is not None:
            progress_cb(trial.number + 1, n_trials)
        return res

    remaining = max(0, n_trials - len(study.trials))
    if remaining > 0:
        study.optimize(objective, n_trials=remaining, n_jobs=n_jobs)

    pareto_points: list[dict[str, Any]] = []
    for t in study.best_trials:
        if t.values is None:
            continue
        pareto_points.append({
            "trial": t.number,
            "objectives": {
                "mean_delay_s": float(t.values[0]),
                "co2_kg": float(t.values[1]),
                "dp_minutes_total": float(t.values[2]),
                "net_city_benefit_inr": -float(t.values[3]),
                "equity_gini_dwell": float(t.values[4]),
            },
            "compliance_rate": float(t.user_attrs.get("compliance_rate", 0.0)),
            "total_cost_inr": float(t.user_attrs.get("total_cost_inr", 0.0)),
            "revenue_inr": float(t.user_attrs.get("revenue_inr", 0.0)),
            "feasible": float(t.user_attrs.get("budget_violation_inr", 0.0)) <= 0.0,
            "params": dict(t.params),
            "scenario_yaml": str(t.user_attrs.get("scenario_yaml", "")),
        })

    payload = {
        "study_name": study_name,
        "n_trials_total": len(study.trials),
        "n_pareto": len(pareto_points),
        "budget_cap_inr": budget_cap_inr,
        "n_seeds": len(seeds),
        "pareto_front": pareto_points,
    }
    out_pareto_path.write_text(json.dumps(payload, indent=2))
    return payload


def main() -> None:
    p = argparse.ArgumentParser(description="Run KerbIQ NSGA-II multi-objective policy optimiser")
    p.add_argument("--trials", type=int, default=80)
    p.add_argument("--seeds", type=int, default=3)
    p.add_argument("--budget", type=float, default=15000.0)
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--jobs", type=int, default=1)
    p.add_argument("--study", type=str, default="kerbiq_nsga2")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args()

    root = Path(__file__).resolve().parents[4]
    res = run_nsga2_study(
        root,
        n_trials=args.trials,
        n_seeds=args.seeds,
        budget_cap_inr=args.budget,
        sampler_seed=args.seed,
        study_name=args.study,
        out_pareto_path=args.out,
        n_jobs=args.jobs,
    )
    print(f"Study {res['study_name']}: {res['n_trials_total']} trials -> {res['n_pareto']} Pareto")


if __name__ == "__main__":
    main()
