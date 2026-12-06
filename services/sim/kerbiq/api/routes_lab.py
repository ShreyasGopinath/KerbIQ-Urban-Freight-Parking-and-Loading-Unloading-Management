"""Policy Lab, Compare and Pareto Explorer endpoints.

- /runs/{id}/summary: KPIs of a (multi-seed) run as mean, sd and 95% CI.
- /compare: KPI differences b - a; paired over common seeds when both runs
  share >= 2 seeds, Welch otherwise, a single difference for single seeds.
- /economics: inputs of the cost-of-inaction counter.
- /demo/pareto: every optimiser trial in the order it ran, Pareto flag and
  the precomputed replay run of each Pareto policy.
- /demo/ablation: Shapley attribution of the composite demo scenario.
"""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Annotated, Any

import numpy as np
from fastapi import APIRouter, Depends, HTTPException, Query
from scipy import stats

from kerbiq.api.paths import get_root, get_store, require_file
from kerbiq.api.schemas import (
    AblationResponse,
    CompareKpi,
    CompareResponse,
    EconomicsResponse,
    KpiStat,
    ParetoResponse,
    ParetoTrial,
    RunSummaryResponse,
)
from kerbiq.api.store import RunStore
from kerbiq.config import SimParams

router = APIRouter()
Store = Annotated[RunStore, Depends(get_store)]
Root = Annotated[Path, Depends(get_root)]

RUN_ID = r"^[A-Za-z0-9_-]{1,80}$"


def _seed_kpis(store: RunStore, run_id: str) -> dict[int, dict[str, float]]:
    """Scalar KPIs per completed seed."""
    out: dict[int, dict[str, float]] = {}
    for seed, d in store.seed_dirs(run_id):
        p = d / "kpis.json"
        if not p.exists():
            continue
        raw: dict[str, Any] = json.loads(p.read_text())
        out[seed] = {
            k: float(v) for k, v in raw.items()
            if isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(float(v))
        }
    return out


def _ci95(values: np.ndarray) -> tuple[float | None, float | None]:
    """(sd, CI half-width) of the mean, t-distribution; None below 2 values."""
    n = len(values)
    if n < 2:
        return None, None
    sd = float(np.std(values, ddof=1))
    return sd, float(stats.t.ppf(0.975, n - 1) * sd / math.sqrt(n))


@router.get("/runs/{run_id}/summary", response_model=RunSummaryResponse)
async def run_summary(run_id: str, store: Store) -> RunSummaryResponse:
    row = store.get_run(run_id)
    if row is None:
        raise HTTPException(status_code=404, detail="Run not found")
    per_seed = _seed_kpis(store, run_id)
    keys = sorted({k for kp in per_seed.values() for k in kp})
    kpis: dict[str, KpiStat] = {}
    for k in keys:
        vals = np.array([kp[k] for kp in per_seed.values() if k in kp], dtype=float)
        sd, ci = _ci95(vals)
        kpis[k] = KpiStat(mean=float(vals.mean()), sd=sd, ci95=ci, n=len(vals))
    seeds = json.loads(row["seeds_json"])
    card_dir = store.seed_dirs(run_id)[0][1] if seeds else None
    card_path = card_dir / "scenario_card.json" if card_dir else None
    card = json.loads(card_path.read_text()) if card_path and card_path.exists() else None
    return RunSummaryResponse(
        run_id=run_id, scenario_name=row["scenario_name"], status=row["status"], seeds=seeds,
        n_seeds_done=len(per_seed), scenario_card=card, kpis=kpis,
    )


@router.get("/compare", response_model=CompareResponse)
async def compare(
    store: Store,
    a: Annotated[str, Query(pattern=RUN_ID)],
    b: Annotated[str, Query(pattern=RUN_ID)],
) -> CompareResponse:
    """Differences b - a for every KPI both runs report."""
    ka, kb = _seed_kpis(store, a), _seed_kpis(store, b)
    if not ka or not kb:
        raise HTTPException(status_code=404, detail="Both runs need completed outputs")
    common = sorted(set(ka) & set(kb))
    keys = sorted(set.intersection(*(set(v) for v in [*ka.values(), *kb.values()])))
    out: dict[str, CompareKpi] = {}
    for k in keys:
        xa = np.array([v[k] for v in ka.values()])
        xb = np.array([v[k] for v in kb.values()])
        if len(common) >= 2:
            d = np.array([kb[s][k] - ka[s][k] for s in common])
            _, ci = _ci95(d)
            if np.std(d) > 0:
                yb = [kb[s][k] for s in common]
                ya = [ka[s][k] for s in common]
                p = float(stats.ttest_rel(yb, ya).pvalue)
            else:  # identical differences: no sampling variation to test
                p = 1.0 if d.mean() == 0 else 0.0
            out[k] = CompareKpi(
                a_mean=float(xa.mean()), b_mean=float(xb.mean()), diff=float(d.mean()),
                ci95=ci, p_value=p, n=len(common), method="paired",
            )
        elif len(xa) >= 2 and len(xb) >= 2:
            se = math.sqrt(xa.var(ddof=1) / len(xa) + xb.var(ddof=1) / len(xb))
            res = stats.ttest_ind(xb, xa, equal_var=False)
            dof = float(getattr(res, "df", min(len(xa), len(xb)) - 1))
            ci = float(stats.t.ppf(0.975, dof) * se) if se > 0 else 0.0
            out[k] = CompareKpi(a_mean=float(xa.mean()), b_mean=float(xb.mean()),
                                diff=float(xb.mean() - xa.mean()), ci95=ci,
                                p_value=float(res.pvalue) if se > 0 else None,
                                n=min(len(xa), len(xb)), method="welch")
        else:
            out[k] = CompareKpi(a_mean=float(xa.mean()), b_mean=float(xb.mean()),
                                diff=float(xb.mean() - xa.mean()), n=1, method="single")
    return CompareResponse(a=a, b=b, kpis=out)


@router.get("/economics", response_model=EconomicsResponse)
async def economics(root: Root) -> EconomicsResponse:
    cal = root / "config/params.calibrated.yaml"
    e = SimParams.load(cal if cal.exists() else root / "config/params.yaml").economics
    return EconomicsResponse(
        driver_vot_inr_per_hr=e.driver_vot_inr_per_hr,
        fuel_price_inr_per_l=e.fuel_price_inr_per_l,
        co2_kg_per_litre_fuel=e.co2_kg_per_litre_fuel,
    )


@router.get("/demo/pareto", response_model=ParetoResponse)
async def demo_pareto(root: Root, store: Store) -> ParetoResponse:
    import optuna

    demo = root / "runs/demo"
    front_path = require_file(demo / "pareto_front.json", "Pareto front not precomputed")
    front = json.loads(front_path.read_text())
    db = require_file(demo / "demo_optuna.db", "Optimiser study not precomputed")
    optuna.logging.set_verbosity(optuna.logging.WARNING)
    study = optuna.load_study(study_name=front["study_name"], storage=f"sqlite:///{db}")
    on_front = {int(p["trial"]) for p in front["pareto_front"]}
    trials: list[ParetoTrial] = []
    for t in sorted(study.trials, key=lambda t: t.number):
        if t.values is None:
            continue
        replay = f"demo_pareto_{t.number}"
        row = store.get_run(replay)
        trials.append(ParetoTrial(
            trial=t.number,
            pareto=t.number in on_front,
            feasible=float(t.user_attrs.get("budget_violation_inr", 0.0)) <= 0.0,
            objectives={
                "mean_delay_s": float(t.values[0]), "co2_kg": float(t.values[1]),
                "dp_minutes_total": float(t.values[2]), "net_city_benefit_inr": -float(t.values[3]),
                "equity_gini_dwell": float(t.values[4]),
            },
            revenue_inr=(
                float(t.user_attrs["revenue_inr"]) if "revenue_inr" in t.user_attrs else None
            ),
            compliance_rate=float(t.user_attrs.get("compliance_rate", 0.0)),
            total_cost_inr=float(t.user_attrs.get("total_cost_inr", 0.0)),
            params=dict(t.params),
            scenario_yaml=str(t.user_attrs.get("scenario_yaml", "")),
            replay_run_id=replay if row is not None and row["status"] == "completed" else None,
        ))
    return ParetoResponse(
        study_name=str(front["study_name"]), n_trials=len(trials), n_seeds=int(front["n_seeds"]),
        budget_cap_inr=float(front["budget_cap_inr"]), trials=trials,
    )


@router.get("/demo/ablation", response_model=AblationResponse)
async def demo_ablation(root: Root) -> AblationResponse:
    p = require_file(
        root / "runs/demo/ablation.json", "Ablation not precomputed; run `make demo-full`",
    )
    return AblationResponse.model_validate_json(p.read_text())


__all__ = ["router"]
