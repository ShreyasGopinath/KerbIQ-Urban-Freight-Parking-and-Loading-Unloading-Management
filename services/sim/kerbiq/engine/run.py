"""CLI entry point for a single simulation run.

Usage:
    python -m kerbiq.engine.run \\
        --scenario scenarios/baseline.yaml \\
        --seed 1 \\
        --out runs/baseline_s1
"""

from __future__ import annotations

import argparse
import time
from datetime import datetime, timezone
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
    write_outputs,
)
from kerbiq.engine.kpis import build_timeseries, compute_kpis
from kerbiq.engine.scenario import (
    Scenario,
    apply_bay_overrides,
    build_policy,
    build_scenario_card,
)
from kerbiq.engine.state import SimState


def _centroid_node(G: nx.MultiDiGraph) -> int:
    """Return the graph node nearest to the spatial centroid of all nodes.

    Used to assign a single depot origin so vehicles traverse non-trivial
    paths. ASSUMPTION: a central depot is a reasonable proxy for a consolidation
    hub or the edge of the study area. Recorded in DECISIONS.md.
    """
    nodes = list(G.nodes())
    xs = np.array([float(G.nodes[n].get("x", 0.0)) for n in nodes])
    ys = np.array([float(G.nodes[n].get("y", 0.0)) for n in nodes])
    cx, cy = float(xs.mean()), float(ys.mean())
    dists = (xs - cx) ** 2 + (ys - cy) ** 2
    return int(nodes[int(dists.argmin())])


def _parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()
    p.add_argument("--scenario", required=True, type=Path)
    p.add_argument("--seed", required=True, type=int)
    p.add_argument("--out", required=True, type=Path)
    p.add_argument("--params", default=Path("config/params.yaml"), type=Path)
    p.add_argument("--graph", default=Path("data/processed/network.graphml"), type=Path)
    p.add_argument("--kerb", default=Path("data/processed/kerb_inventory.geojson"), type=Path)
    p.add_argument("--deliveries", default=Path("data/processed/deliveries.parquet"), type=Path)
    return p.parse_args()


def run_one(
    scenario: Scenario,
    params: SimParams,
    seed: int,
    graph_path: Path,
    kerb_path: Path,
    deliveries_path: Path,
    out_dir: Path,
) -> dict[str, Any]:
    start_wall = time.perf_counter()
    start_ts = datetime.now(timezone.utc).isoformat()

    # Load inputs
    G = load_graph(graph_path)
    edges = build_edge_states(G)
    kerb_gdf = gpd.read_file(kerb_path)
    bays, bay_coords = build_bay_states(kerb_gdf, params.network.crs)
    apply_bay_overrides(bays, scenario.bay_overrides)
    deliveries = pd.read_parquet(deliveries_path)

    # Assign a depot origin so vehicles take non-trivial routes.
    # ASSUMPTION: centroid node proxies a consolidated delivery hub.
    depot = _centroid_node(G)
    vehicles_list = build_vehicles(deliveries, pd.DataFrame(), G=G, depot_node=depot)

    # State
    rng = np.random.default_rng(seed)
    state = SimState(
        t_now=float(params.engine.sim_start_s),
        rng=rng, edges=edges, bays=bays,
        vehicles={v.id: v for v in vehicles_list},
        bay_coords=bay_coords,
    )

    # Policy & Enforcement
    policy = build_policy(scenario)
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
    enforcement = EnforcementModel(params.enforcement, scenario.enforcement)

    # Run
    sim = Simulation(G, state, eff_params, policy, enforcement=enforcement)
    sim.run()

    # Outputs
    kpis = compute_kpis(state, eff_params)
    ts = build_timeseries(state, eff_params)
    wall = time.perf_counter() - start_wall
    card = build_scenario_card(
        scenario, seed, eff_params.model_dump(), start_ts, wall, policy=policy,
    )
    write_outputs(
        out_dir, kpis, state.event_log, ts, state.trajectory_log, card,
        edge_speeds=sim.edge_speeds.to_frame() if sim.edge_speeds is not None else None,
    )
    return kpis


def main() -> None:
    args = _parse_args()
    scenario = Scenario.load(args.scenario)
    params = SimParams.load(args.params)
    kpis = run_one(
        scenario, params, args.seed,
        args.graph, args.kerb, args.deliveries, args.out,
    )
    print(f"Run complete → {args.out}")
    for k, v in sorted(kpis.items()):
        if isinstance(v, float):
            print(f"  {k:30s} {v:.3f}")
        elif isinstance(v, dict):
            print(f"  {k:30s} {{...({len(v)} keys)}}")
        else:
            print(f"  {k:30s} {v}")


if __name__ == "__main__":
    main()
