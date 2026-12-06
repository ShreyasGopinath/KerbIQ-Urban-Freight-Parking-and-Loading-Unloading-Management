"""In-memory simulation runner for calibration, sensitivity, and batch analysis.

Avoids repeated GraphML / GeoJSON / Parquet disk I/O across dozens or hundreds
of simulation evaluations while remaining 100% deterministic per seed.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import numpy as np
import pandas as pd

from kerbiq.config import SimParams
from kerbiq.engine.enforcement import EnforcementModel
from kerbiq.engine.engine import Simulation
from kerbiq.engine.io import (
    build_bay_states,
    build_edge_states,
    build_vehicles,
    load_graph,
)
from kerbiq.engine.kpis import compute_kpis
from kerbiq.engine.run import _centroid_node
from kerbiq.engine.scenario import Scenario, apply_bay_overrides, build_policy
from kerbiq.engine.state import SimState
from kerbiq.engine.vehicle import EdgeKey


@dataclass
class SimAssets:
    """Pre-loaded static assets for fast repeated simulation runs."""

    G: nx.MultiDiGraph
    kerb_gdf: gpd.GeoDataFrame
    deliveries: pd.DataFrame
    depot_node: int


def load_assets(root: Path) -> SimAssets:
    """Load graph, kerb inventory, and deliveries from the processed cache."""
    proc = root / "services/sim/data/processed"
    if not (proc / "network.graphml").exists():
        proc = root / "data/processed"
    G = load_graph(proc / "network.graphml")
    kerb_gdf = gpd.read_file(proc / "kerb_inventory.geojson")
    deliveries = pd.read_parquet(proc / "deliveries.parquet")
    depot_node = _centroid_node(G)
    return SimAssets(G=G, kerb_gdf=kerb_gdf, deliveries=deliveries, depot_node=depot_node)


def run_in_memory(
    assets: SimAssets,
    scenario: Scenario,
    params: SimParams,
    seed: int,
    *,
    demand_scale: float | None = None,
) -> tuple[dict[str, Any], SimState]:
    """Run one deterministic simulation in memory and return (kpis, state)."""
    edges = build_edge_states(assets.G)
    bays, bay_coords = build_bay_states(assets.kerb_gdf, params.network.crs)
    apply_bay_overrides(bays, scenario.bay_overrides)

    df = assets.deliveries
    if demand_scale is not None and abs(demand_scale - 1.0) > 1e-9:
        scale_rng = np.random.default_rng(seed + 10_000)
        if demand_scale < 1.0:
            mask = scale_rng.random(len(df)) < demand_scale
            df = df.loc[mask].reset_index(drop=True)
        else:
            extra_frac = demand_scale - 1.0
            n_extra = int(round(len(df) * extra_frac))
            if n_extra > 0:
                idx = scale_rng.integers(0, len(df), size=n_extra)
                extra = df.iloc[idx].copy()
                extra["delivery_id"] = np.arange(
                    int(df["delivery_id"].max()) + 1,
                    int(df["delivery_id"].max()) + 1 + n_extra,
                )
                df = pd.concat([df, extra], ignore_index=True)

    vehicles_list = build_vehicles(
        df, pd.DataFrame(), G=assets.G, depot_node=assets.depot_node
    )

    rng = np.random.default_rng(seed)
    state = SimState(
        t_now=float(params.engine.sim_start_s),
        rng=rng,
        edges=edges,
        bays=bays,
        vehicles={v.id: v for v in vehicles_list},
        bay_coords=bay_coords,
    )

    eff_params = params
    if scenario.enforcement is not None:
        ov = scenario.enforcement
        enf_updates: dict[str, Any] = {"intensity_scale": ov.intensity_scale}
        if ov.fine_amount_inr is not None:
            enf_updates["fine_amount_inr"] = ov.fine_amount_inr
        if ov.force_depart_on_fine is not None:
            enf_updates["force_depart_on_fine"] = ov.force_depart_on_fine
        enf_updates["fine_probability_per_min"] = min(
            1.0, params.enforcement.fine_probability_per_min * ov.intensity_scale
        )
        eff_params = params.model_copy(
            update={"enforcement": params.enforcement.model_copy(update=enf_updates)}
        )

    policy = build_policy(scenario)
    enforcement = EnforcementModel(params.enforcement, scenario.enforcement)
    sim = Simulation(
        assets.G, state, eff_params, policy, enforcement=enforcement, record_edge_speeds=False,
    )
    sim.run()
    kpis = compute_kpis(state, eff_params)
    return kpis, state


def top_dp_edges(kpis: dict[str, Any], top_n: int = 10) -> list[tuple[str, float]]:
    """Return top-N edges by double-parking minutes from a KPI dict."""
    by_edge: dict[str, float] = kpis.get("dp_minutes_by_edge", {})
    return sorted(by_edge.items(), key=lambda kv: -kv[1])[:top_n]


__all__ = ["SimAssets", "load_assets", "run_in_memory", "top_dp_edges", "EdgeKey"]
