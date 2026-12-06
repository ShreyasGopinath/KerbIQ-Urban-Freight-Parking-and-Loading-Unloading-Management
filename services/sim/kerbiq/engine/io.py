"""Load simulation inputs (graph, kerb inventory, deliveries) and write outputs."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import geopandas as gpd
import networkx as nx
import numpy as np
import osmnx as ox
import pandas as pd

from kerbiq.engine.state import BayState, EdgeState, TrajectoryEntry
from kerbiq.engine.vehicle import EdgeKey, Vehicle


def load_graph(graph_path: Path) -> nx.MultiDiGraph:
    return ox.load_graphml(graph_path)


def build_edge_states(G: nx.MultiDiGraph) -> dict[EdgeKey, EdgeState]:
    edges: dict[EdgeKey, EdgeState] = {}
    for u, v, k, data in G.edges(keys=True, data=True):
        length = float(data.get("length", 1.0))
        try:
            speed = float(data.get("speed_kmh", 20.0))
        except (ValueError, TypeError):
            speed = 20.0
        try:
            lanes = int(data.get("lanes_int", 1))
        except (ValueError, TypeError):
            lanes = 1
        try:
            cap = float(data.get("capacity_veh_h", 400.0))
        except (ValueError, TypeError):
            cap = 400.0
        hw = data.get("highway", "residential")
        if isinstance(hw, list):
            hw = hw[0]
        key: EdgeKey = (int(u), int(v), int(k))
        t0 = length / max(speed * 1000.0 / 3600.0, 0.1)
        edges[key] = EdgeState(
            key=key, length_m=length, speed_kmh=speed, lanes=lanes,
            c_base_veh_h=cap, highway=str(hw), t0_s=t0,
        )
    return edges


def build_bay_states(
    kerb_gdf: gpd.GeoDataFrame,
    proj_crs: str,
) -> tuple[dict[str, BayState], list[tuple[str, EdgeKey, float, float]]]:
    """Return (bay_states_by_id, spatial_index) in the projected CRS."""
    if kerb_gdf.crs is None or str(kerb_gdf.crs).upper() not in ("EPSG:32643",):
        kerb_proj = kerb_gdf.to_crs(proj_crs)
    else:
        kerb_proj = kerb_gdf

    bays: dict[str, BayState] = {}
    coords: list[tuple[str, EdgeKey, float, float]] = []
    # to_dict("records") is ~10x faster than iterrows() for 7k+ bays (no per-row Series).
    cap_cols = [c for c in kerb_proj.columns if str(c).startswith("cap_")]
    for row in kerb_proj.to_dict("records"):
        bay_id = str(row["bay_id"])
        caps: dict[str, int] = {}
        for col in cap_cols:
            try:
                caps[col[4:]] = int(row[col])
            except (ValueError, TypeError):
                pass
        geom = row.get("geometry")
        cx = float(geom.centroid.x) if geom is not None else 0.0
        cy = float(geom.centroid.y) if geom is not None else 0.0
        allowed = row.get("allowed_classes")
        if isinstance(allowed, str):
            allowed_list = [c.strip() for c in allowed.strip("[]").split(",") if c.strip()]
        elif isinstance(allowed, (list, tuple)):
            allowed_list = [str(c) for c in allowed]
        else:
            allowed_list = ["goods3w", "lcv", "mcv", "cargobike"]
        ek: EdgeKey = (int(row["edge_u"]), int(row["edge_v"]), int(row["edge_key"]))
        state = BayState(
            bay_id=bay_id, edge_u=ek[0], edge_v=ek[1], edge_key=ek[2],
            side=str(row.get("side", "L")),
            length_m=float(row.get("length_m", 6.0)),
            legal_flag=int(row.get("legal_flag", 1)),
            allowed_classes=allowed_list,
            centroid_x=cx, centroid_y=cy,
            price_per_hour=float(row.get("price_per_hour", 0.0)),
            capacity_by_class=caps,
        )
        bays[bay_id] = state
        coords.append((bay_id, ek, cx, cy))
    return bays, coords


def _depot_origin(
    G: nx.MultiDiGraph,
    depot_node: int,
) -> EdgeKey | None:
    """Return the first outgoing edge of *depot_node*, or None if isolated."""
    for nbr in G.successors(depot_node):
        keys = list(G[depot_node][nbr].keys())
        if keys:
            return (int(depot_node), int(nbr), int(keys[0]))
    return None


def build_vehicles(
    deliveries: pd.DataFrame,
    pois: pd.DataFrame,  # noqa: ARG001  kept for future POI-level attributes
    G: nx.MultiDiGraph | None = None,
    depot_node: int | None = None,
) -> list[Vehicle]:
    """Produce Vehicle objects, one per delivery row.

    If *G* and *depot_node* are provided, every vehicle originates from that
    node so routing exercises non-trivial paths. Otherwise (synthetic tests)
    origin equals the destination edge — the vehicle traverses one edge.
    """
    depot_edge: EdgeKey | None = None
    if G is not None and depot_node is not None:
        depot_edge = _depot_origin(G, depot_node)

    out: list[Vehicle] = []
    for rec in deliveries.to_dict("records"):
        row: dict[str, Any] = rec  # type: ignore[assignment]
        dest: EdgeKey = (int(row["edge_u"]), int(row["edge_v"]), int(row["edge_key"]))
        origin = depot_edge if (depot_edge is not None and depot_edge != dest) else dest
        v = Vehicle(
            id=int(row["delivery_id"]),
            cls=str(row["vehicle_class"]),
            origin_edge=origin,
            dest_edge=dest,
            dest_offset_m=float(row["offset_m"]),
            scheduled_s=float(row["arrival_time_s"]),
            dwell_s=float(row["dwell_s"]),
            poi_id=str(row["poi_id"]),
        )
        out.append(v)
    return out


def write_outputs(
    out_dir: Path,
    kpis: dict[str, Any],
    events: list[dict[str, Any]],
    timeseries: pd.DataFrame,
    trajectories: dict[int, TrajectoryEntry],
    scenario_card: dict[str, Any],
    edge_speeds: pd.DataFrame | None = None,
) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)

    with open(out_dir / "kpis.json", "w") as fh:
        json.dump(kpis, fh, indent=2, sort_keys=True, default=_json_default)

    # Events: build with a consistent schema so nullable columns are explicit
    if events:
        events_df = pd.DataFrame(events)
        for col in ("mode", "fine", "bay_id", "price"):
            if col not in events_df.columns:
                events_df[col] = None
    else:
        events_df = pd.DataFrame(
            columns=["t", "event", "vehicle_id", "mode", "fine", "bay_id", "price"],
        )
    events_df.to_parquet(out_dir / "events.parquet", index=False)

    timeseries.to_parquet(out_dir / "timeseries.parquet", index=False)

    # Compact trajectories: one row per vehicle, list-columns for time series.
    # vehicle_class and poi_id are stored once per vehicle (not repeated per point).
    traj_rows: list[dict[str, Any]] = []
    for vid, entry in trajectories.items():
        if not entry.points:
            continue
        ts_list, xs_list, ys_list, states_list = zip(*entry.points)
        traj_rows.append({
            "vehicle_id": vid,
            "vehicle_class": entry.cls,
            "poi_id": entry.poi_id,
            "t_s": list(ts_list),
            "x": list(xs_list),
            "y": list(ys_list),
            "state": list(states_list),
        })
    pd.DataFrame(traj_rows).to_parquet(out_dir / "trajectories.parquet", index=False)

    if edge_speeds is not None:
        edge_speeds.to_parquet(out_dir / "edge_speeds.parquet", index=False)

    with open(out_dir / "scenario_card.json", "w") as fh:
        json.dump(scenario_card, fh, indent=2, sort_keys=True, default=_json_default)


def _json_default(obj: Any) -> Any:
    if isinstance(obj, (np.floating,)):
        return float(obj)
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    raise TypeError(f"Not JSON serialisable: {type(obj).__name__}")


__all__ = [
    "load_graph", "build_edge_states", "build_bay_states",
    "build_vehicles", "write_outputs",
]
