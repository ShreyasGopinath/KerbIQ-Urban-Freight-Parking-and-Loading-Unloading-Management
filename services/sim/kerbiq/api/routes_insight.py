"""Kerb Inspector, Impact Report and documentation endpoints.

- /runs/{id}/bays/{bay}/profile: one bay over all seeds of a run.
- /runs/{id}/bays-busiest: legal bays ranked by stops per day.
- /impact?a=&b=: city-level effects of b vs a with 95% CIs (paired over seeds).
- /docs/{name}: whitelisted project docs (assumptions, validation) as markdown.

Net city benefit per simulated day (same definition as the optimiser):
    kerb revenue + fines − programme cost − vehicle-hours lost × value of time
"""

from __future__ import annotations

import json
import math
from collections import defaultdict
from pathlib import Path
from typing import Annotated, Any, Literal

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query
from scipy import stats

from kerbiq.api.paths import get_root, get_store, load_json_cached, processed_dir
from kerbiq.api.routes_replay import stop_intervals
from kerbiq.api.schemas import (
    BayProfileResponse,
    BayStop,
    BusiestBaysResponse,
    BusyBay,
    DocResponse,
    ImpactMetric,
    ImpactResponse,
)
from kerbiq.api.store import RunStore
from kerbiq.config import SimParams
from kerbiq.engine.costs import programme_cost
from kerbiq.engine.scenario import Scenario

router = APIRouter()
Store = Annotated[RunStore, Depends(get_store)]
Root = Annotated[Path, Depends(get_root)]
RUN_ID = r"^[A-Za-z0-9_-]{1,80}$"
DOCS = {"assumptions": "docs/ASSUMPTIONS.md", "validation": "docs/VALIDATION.md"}


def _params(root: Path) -> SimParams:
    cal = root / "config/params.calibrated.yaml"
    return SimParams.load(cal if cal.exists() else root / "config/params.yaml")


def _seed_outputs(store: RunStore, run_id: str) -> list[tuple[int, Path]]:
    if store.get_run(run_id) is None:
        raise HTTPException(status_code=404, detail="Run not found")
    dirs = [(s, d) for s, d in store.seed_dirs(run_id) if (d / "events.parquet").exists()]
    if not dirs:
        raise HTTPException(status_code=404, detail="Run has no completed outputs")
    return dirs


def _window(d: Path) -> tuple[float, float]:
    ts = pd.read_parquet(d / "timeseries.parquet", columns=["bin_start_s"])
    s = ts["bin_start_s"].to_numpy(float)
    step = float(s[1] - s[0]) if len(s) > 1 else 300.0
    return float(s[0]), float(s[-1] + step)


@router.get("/runs/{run_id}/bays/{bay_id}/profile", response_model=BayProfileResponse)
async def bay_profile(run_id: str, bay_id: str, store: Store, root: Root) -> BayProfileResponse:
    kerb = load_json_cached(processed_dir(root) / "kerb_inventory.geojson")
    feat = next((f for f in kerb["features"] if f["properties"]["bay_id"] == bay_id), None)
    if feat is None:
        raise HTTPException(status_code=404, detail=f"Bay {bay_id!r} not in the inventory")
    p = feat["properties"]
    edge = (int(p["edge_u"]), int(p["edge_v"]), int(p["edge_key"]))
    caps = [int(v) for k, v in p.items() if str(k).startswith("cap_") and v is not None]
    dirs = _seed_outputs(store, run_id)
    dl = pd.read_parquet(
        processed_dir(root) / "deliveries.parquet",
        columns=["delivery_id", "edge_u", "edge_v", "edge_key"],
    )
    dest = {
        int(u): (int(a), int(b), int(c))
        for u, a, b, c in zip(dl.delivery_id, dl.edge_u, dl.edge_v, dl.edge_key)
    }
    t0, t1 = _window(dirs[0][1])
    hours = list(range(int(t0 // 3600), int(math.ceil(t1 / 3600))))
    cls_min: dict[str, float] = defaultdict(float)
    cls_n: dict[str, float] = defaultdict(float)
    illegal: dict[str, float] = {"double": 0.0, "footpath": 0.0}
    revenue = 0.0
    heat: list[list[float]] = []
    timeline: list[BayStop] = []
    for i, (_, d) in enumerate(dirs):
        ev = pd.read_parquet(d / "events.parquet")
        tr = pd.read_parquet(d / "trajectories.parquet", columns=["vehicle_id", "vehicle_class"])
        cls = dict(zip(tr.vehicle_id.astype(int), tr.vehicle_class.astype(str)))
        price: dict[int, float] = {}
        if "price" in ev.columns:
            starts = ev[(ev.event == 4) & (ev.bay_id == bay_id)]
            price = {
                int(v): float(x) for v, x in zip(starts.vehicle_id, starts.price) if pd.notna(x)
            }
        row = [0.0] * len(hours)
        for s in stop_intervals(ev, t1):
            if s.mode == "legal" and s.bay_id == bay_id:
                c = cls.get(s.vehicle_id, "unknown")
                mins = (s.t_end - s.t_start) / 60.0
                cls_min[c] += mins
                cls_n[c] += 1
                revenue += price.get(s.vehicle_id, 0.0) * mins / 60.0
                for h_i, h in enumerate(hours):
                    ov = min(s.t_end, (h + 1) * 3600) - max(s.t_start, h * 3600)
                    if ov > 0:
                        row[h_i] += ov / 60.0
                if i == 0:
                    timeline.append(
                        BayStop(
                            t_start=s.t_start,
                            t_end=s.t_end,
                            vehicle_class=c,
                            price_per_hour=price.get(s.vehicle_id),
                        )
                    )
            elif s.mode in illegal and dest.get(s.vehicle_id) == edge:
                illegal[s.mode] += (s.t_end - s.t_start) / 60.0
        heat.append([round(x, 2) for x in row])
    n = len(dirs)
    return BayProfileResponse(
        run_id=run_id,
        bay_id=bay_id,
        legal=int(p.get("legal_flag", 1)) == 1,
        length_m=float(p.get("length_m", 0.0)),
        capacity=max(caps, default=0),
        edge=list(edge),
        seeds=[s for s, _ in dirs],
        timeline=timeline,
        class_minutes={k: v / n for k, v in cls_min.items()},
        class_stops={k: v / n for k, v in cls_n.items()},
        illegal_minutes={k: v / n for k, v in illegal.items()},
        revenue_inr=revenue / n,
        hours=hours,
        heatmap=heat,
    )


@router.get("/runs/{run_id}/bays-busiest", response_model=BusiestBaysResponse)
async def busiest_bays(
    run_id: str,
    store: Store,
    limit: Annotated[int, Query(ge=1, le=100)] = 12,
) -> BusiestBaysResponse:
    dirs = _seed_outputs(store, run_id)
    stops: dict[str, float] = defaultdict(float)
    mins: dict[str, float] = defaultdict(float)
    for _, d in dirs:
        _, t1 = _window(d)
        for s in stop_intervals(pd.read_parquet(d / "events.parquet"), t1):
            if s.mode == "legal" and s.bay_id:
                stops[s.bay_id] += 1
                mins[s.bay_id] += (s.t_end - s.t_start) / 60.0
    n = len(dirs)
    ranked = sorted(stops, key=lambda b: (-stops[b], b))[:limit]
    return BusiestBaysResponse(
        run_id=run_id,
        n_seeds=n,
        bays=[
            BusyBay(bay_id=b, stops_per_day=stops[b] / n, occupied_min_per_day=mins[b] / n)
            for b in ranked
        ],
    )


def _scenario_of(card: dict[str, Any], root: Path) -> Scenario:
    if isinstance(card.get("scenario"), dict):
        return Scenario.model_validate(card["scenario"])
    path = root / "scenarios" / f"{card.get('scenario_name', '')}.yaml"
    if path.exists():
        return Scenario.load(path)
    raise HTTPException(
        status_code=422,
        detail=(
            f"Run of {card.get('scenario_name')!r} predates stored scenarios and is not a preset: "
            "programme cost unknown. Re-run it to include it in the Impact Report."
        ),
    )


SeedKpis = dict[int, dict[str, float]]


def _per_seed(
    store: RunStore,
    run_id: str,
    root: Path,
    vot: float,
) -> tuple[SeedKpis, dict[str, float], dict[str, Any]]:
    dirs = _seed_outputs(store, run_id)
    card: dict[str, Any] = json.loads((dirs[0][1] / "scenario_card.json").read_text())
    cost = programme_cost(_scenario_of(card, root), _params(root).economics)
    out: dict[int, dict[str, float]] = {}
    for seed, d in dirs:
        k = json.loads((d / "kpis.json").read_text())
        net = (
            float(k["revenue_inr"])
            + float(k["fines_inr"])
            - cost["total"]
            - float(k["veh_hours_lost"]) * vot
        )
        out[seed] = {
            "net_benefit": net,
            "vhl": float(k["veh_hours_lost"]),
            "co2": float(k["co2_kg"]),
            "gini": float(k["equity_gini_dwell"]),
            "dp": float(k["dp_minutes_total"]),
            "compliance": float(k["compliance_rate"]),
            "delay": float(k["mean_delay_s"]),
        }
    card = {
        k: card.get(k)
        for k in (
            "scenario_name",
            "description",
            "config_sha256",
            "scenario_sha256",
            "git_sha",
            "summary",
        )
    } | {"seeds": [s for s, _ in dirs]}
    return out, cost, card


# effect sign: +1 when larger b - a is good, -1 when smaller is good
_IMPACT = {
    "net_benefit": 1,
    "vhl": -1,
    "co2": -1,
    "gini": -1,
    "dp": -1,
    "compliance": 1,
    "delay": -1,
}


@router.get("/impact", response_model=ImpactResponse)
async def impact(
    store: Store,
    root: Root,
    a: Annotated[str, Query(pattern=RUN_ID)],
    b: Annotated[str, Query(pattern=RUN_ID)],
) -> ImpactResponse:
    econ = _params(root).economics
    ka, ca, carda = _per_seed(store, a, root, econ.driver_vot_inr_per_hr)
    kb, cb, cardb = _per_seed(store, b, root, econ.driver_vot_inr_per_hr)
    common = sorted(set(ka) & set(kb))
    method: Literal["paired", "welch", "single"] = (
        "paired" if len(common) >= 2 else ("welch" if len(ka) >= 2 and len(kb) >= 2 else "single")
    )
    metrics: dict[str, ImpactMetric] = {}
    for key, sign in _IMPACT.items():
        xa = np.array([v[key] for v in ka.values()])
        xb = np.array([v[key] for v in kb.values()])
        ci: float | None = None
        p: float | None = None
        if method == "paired":
            d = np.array([sign * (kb[s][key] - ka[s][key]) for s in common])
            eff = float(d.mean())
            sd = float(d.std(ddof=1))
            if sd > 0:
                ci = float(stats.t.ppf(0.975, len(d) - 1) * sd / math.sqrt(len(d)))
                p = float(stats.ttest_1samp(d, 0.0).pvalue)
            else:
                ci, p = 0.0, (1.0 if eff == 0 else 0.0)
            n = len(common)
        else:
            eff = float(sign * (xb.mean() - xa.mean()))
            n = min(len(xa), len(xb))
            if method == "welch":
                se = math.sqrt(xa.var(ddof=1) / len(xa) + xb.var(ddof=1) / len(xb))
                if se > 0:
                    r = stats.ttest_ind(xb, xa, equal_var=False)
                    ci = float(stats.t.ppf(0.975, float(getattr(r, "df", n - 1))) * se)
                    p = float(r.pvalue)
        metrics[key] = ImpactMetric(
            a_mean=float(xa.mean()), b_mean=float(xb.mean()), effect=eff, ci95=ci, p_value=p, n=n
        )
    return ImpactResponse(
        a=a,
        b=b,
        method=method,
        n_seeds=len(common) if method == "paired" else min(len(ka), len(kb)),
        metrics=metrics,
        costs={a: ca, b: cb},
        cards={a: carda, b: cardb},
        economics={
            "driver_vot_inr_per_hr": econ.driver_vot_inr_per_hr,
            "fuel_price_inr_per_l": econ.fuel_price_inr_per_l,
            "co2_kg_per_litre_fuel": econ.co2_kg_per_litre_fuel,
        },
    )


@router.get("/docs/{name}", response_model=DocResponse)
async def project_doc(name: str, root: Root) -> DocResponse:
    rel = DOCS.get(name)
    if rel is None:
        raise HTTPException(status_code=404, detail=f"Unknown document {name!r}")
    return DocResponse(name=name, markdown=(root / rel).read_text())


__all__ = ["router"]
