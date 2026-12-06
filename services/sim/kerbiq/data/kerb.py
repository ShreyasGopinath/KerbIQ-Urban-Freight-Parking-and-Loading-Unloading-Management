"""Generate the kerb bay inventory from the network graph.

Each eligible edge's kerb is split into bays of configurable length. Kerb
ownership: a two-way street's directed edges each own their nearside (left,
left-hand traffic) kerb; a one-way edge owns both kerbs. Bays are kept
``junction_buffer_m`` clear of true intersections (>= 3 distinct neighbours).
A manual override file (data/raw/kerb_overrides.geojson) can add, update,
or delete individual bays after the initial generation.
"""

from __future__ import annotations

import hashlib
import math
from pathlib import Path

import geopandas as gpd
import networkx as nx
import osmnx as ox
import pandas as pd
from shapely.geometry import LineString, Point
from shapely.ops import substring

from kerbiq.config import SimParams

CACHE_KERB = Path("data/processed/kerb_inventory.geojson")
OVERRIDES_PATH = Path("data/raw/kerb_overrides.geojson")

# Perpendicular offset from edge centreline (metres) for bay geometry
_SIDE_OFFSET_M = 1.5


def _junction_node_ids(G: nx.MultiDiGraph) -> set[int]:
    """Return node IDs that are true intersections.

    Modelling meaning: a junction is a node where three or more *distinct*
    streets meet. Neighbours are counted undirected and de-duplicated, so a
    mid-block node on a two-way street (in 2 + out 2 directed edges, but only
    2 neighbours) is NOT a junction, and a dead end is not one either.
    """
    junctions: set[int] = set()
    for node in G.nodes():
        nbrs = (set(G.successors(node)) | set(G.predecessors(node))) - {node}
        if len(nbrs) >= 3:
            junctions.add(int(node))
    return junctions


def _trim_junction_ends(
    line: LineString, u_junction: bool, v_junction: bool, buffer_m: float,
) -> LineString | None:
    """Remove the no-stopping clearance at each junction end of a kerb line.

    Returns None when nothing usable remains (IRC intersection clearance
    intent: no loading within ``buffer_m`` of a junction).
    """
    start = buffer_m if u_junction else 0.0
    end = line.length - (buffer_m if v_junction else 0.0)
    if end - start <= 0.0:
        return None
    if start == 0.0 and end == line.length:
        return line
    return substring(line, start, end)  # type: ignore[no-any-return,unused-ignore]


def _kerb_sides(oneway: object) -> list[tuple[str, float]]:
    """Kerb sides a directed edge owns, as (label, signed offset).

    Bengaluru drives on the left, so a vehicle stops at its *nearside* (left)
    kerb. On a two-way street both directed edges exist and each owns its
    left kerb, so every physical kerb is represented exactly once. A one-way
    edge has no opposing twin, so it owns both kerbs.
    """
    is_oneway = str(oneway).lower() in ("true", "1", "yes", "-1")
    if is_oneway:
        return [("L", _SIDE_OFFSET_M), ("R", -_SIDE_OFFSET_M)]
    return [("L", _SIDE_OFFSET_M)]


def _offset_line(line: LineString, offset: float) -> LineString:
    """Return a line offset perpendicularly by offset metres (positive = left)."""
    try:
        result = line.offset_curve(offset)
        if result is None or result.is_empty:
            return line
        return result  # type: ignore[return-value,unused-ignore]
    except Exception:  # noqa: BLE001
        return line


def _deterministic_legal(bay_id: str, legal_share: float) -> bool:
    """Assign legal status deterministically from bay_id hash."""
    h = int(hashlib.md5(bay_id.encode()).hexdigest(), 16)
    threshold = int(legal_share * (2**32))
    return (h & 0xFFFFFFFF) < threshold


def _split_edge_into_bays(
    u: int,
    v: int,
    key: int,
    line: LineString,
    params: SimParams,
    sides: list[tuple[str, float]] | None = None,
) -> list[dict[str, object]]:
    """Split one edge's kerb(s) into bays, returning a list of bay dicts.

    ``sides`` defaults to both kerbs (see :func:`_kerb_sides`).
    """
    kerb = params.kerb
    bay_len = kerb.bay_length_m
    min_residual = kerb.min_residual_bay_m
    edge_len = line.length

    if edge_len < bay_len:
        return []

    n_full = int(edge_len // bay_len)
    residual = edge_len - n_full * bay_len
    n_bays = n_full + (1 if residual >= min_residual else 0)

    if n_bays == 0:
        return []

    # Compute actual bay length (distribute residual evenly or keep fixed)
    actual_bay_len = edge_len / n_bays

    bays: list[dict[str, object]] = []
    both = [("L", _SIDE_OFFSET_M), ("R", -_SIDE_OFFSET_M)]
    for side, sign in sides if sides is not None else both:
        for i in range(n_bays):
            start = i * actual_bay_len
            end = (i + 1) * actual_bay_len
            segment = substring(line, start, end)
            if segment.is_empty:
                continue

            # Offset to represent kerb side
            bay_line = _offset_line(segment, sign)
            centroid: Point = bay_line.centroid

            bay_id = f"{u}_{v}_{key}_{side}_{i}"
            legal = _deterministic_legal(bay_id, kerb.legal_share)

            # Capacity per vehicle class
            capacity: dict[str, int] = {}
            for cls, fp in params.vehicles.footprints.items():
                capacity[cls] = max(1, math.floor(actual_bay_len / fp.length_m))

            bays.append(
                {
                    "bay_id": bay_id,
                    "edge_u": u,
                    "edge_v": v,
                    "edge_key": key,
                    "side": side,
                    "length_m": round(actual_bay_len, 3),
                    "legal_flag": int(legal),
                    "allowed_classes": kerb.allowed_classes_default,
                    "schedule": "00:00-24:00",
                    "price_per_hour": 0.0,
                    "geometry": bay_line,
                    "centroid_x": centroid.x,
                    "centroid_y": centroid.y,
                    **{f"cap_{cls}": cap for cls, cap in capacity.items()},
                }
            )
    return bays


def build_kerb_inventory(
    params: SimParams,
    graph: nx.MultiDiGraph,
    *,
    force: bool = False,
    cache_path: Path | None = None,
    overrides_path: Path | None = None,
) -> gpd.GeoDataFrame:
    """Generate and cache the kerb bay inventory.

    Applies manual overrides from kerb_overrides.geojson if the file exists.
    """
    path = cache_path if cache_path is not None else CACHE_KERB
    path.parent.mkdir(parents=True, exist_ok=True)

    if path.exists() and not force:
        return gpd.read_file(path)

    kerb = params.kerb
    excluded = set(kerb.excluded_highway_types)
    buf = kerb.junction_buffer_m
    junctions = _junction_node_ids(graph)

    all_bays: list[dict[str, object]] = []

    _nodes_gdf, edges_gdf = ox.graph_to_gdfs(graph)

    for (u, v, key), row in edges_gdf.iterrows():
        # Filter excluded highway types
        hw = row.get("highway", "unclassified")
        if isinstance(hw, list):
            hw = hw[0]
        if hw in excluded:
            continue

        line: LineString = row.geometry
        if line is None or line.is_empty:
            continue

        u_int, v_int = int(u), int(v)
        trimmed = _trim_junction_ends(line, u_int in junctions, v_int in junctions, buf)
        if trimmed is None or trimmed.length < kerb.bay_length_m:
            continue

        bays = _split_edge_into_bays(
            u_int, v_int, int(key), trimmed, params, sides=_kerb_sides(row.get("oneway", False)),
        )
        all_bays.extend(bays)

    proj_crs = graph.graph.get("crs", "EPSG:32643")
    if not all_bays:
        gdf = gpd.GeoDataFrame(
            columns=["bay_id"], geometry="geometry", crs=proj_crs
        )
    else:
        gdf = gpd.GeoDataFrame(all_bays, geometry="geometry", crs=proj_crs)
        gdf = gdf.to_crs("EPSG:4326")

    # Apply overrides
    ovr_path = overrides_path if overrides_path is not None else OVERRIDES_PATH
    gdf = _apply_overrides(gdf, ovr_path)

    gdf.to_file(path, driver="GeoJSON")
    return gdf


def _apply_overrides(
    gdf: gpd.GeoDataFrame,
    overrides_path: Path,
) -> gpd.GeoDataFrame:
    """Merge manual overrides into the bay inventory."""
    if not overrides_path.exists():
        return gdf

    ovr = gpd.read_file(overrides_path)
    if ovr.empty or "action" not in ovr.columns:
        return gdf

    # delete
    to_delete = set(ovr.loc[ovr["action"] == "delete", "bay_id"].dropna().tolist())
    if to_delete:
        gdf = gdf[~gdf["bay_id"].isin(to_delete)].copy()

    # update
    updates = ovr[ovr["action"] == "update"]
    for _, upd_row in updates.iterrows():
        bid = upd_row.get("bay_id")
        if bid is None:
            continue
        mask = gdf["bay_id"] == bid
        for col in upd_row.index:
            if col in ("action", "bay_id", "geometry"):
                continue
            if pd.notna(upd_row[col]) and col in gdf.columns:
                gdf.loc[mask, col] = upd_row[col]

    # add
    to_add = ovr[ovr["action"] == "add"]
    if not to_add.empty:
        gdf = pd.concat([gdf, to_add.drop(columns=["action"], errors="ignore")], ignore_index=True)
        gdf = gpd.GeoDataFrame(gdf, geometry="geometry", crs="EPSG:4326")

    return gdf


def _print_stats(gdf: gpd.GeoDataFrame) -> None:
    total = len(gdf)
    legal = int(gdf["legal_flag"].sum()) if "legal_flag" in gdf.columns else 0
    illegal = total - legal
    share = legal / total if total > 0 else 0.0
    print(
        f"Bays     |  total: {total}  legal: {legal}  illegal: {illegal}"
        f"  legal share: {share:.1%}"
    )


if __name__ == "__main__":
    from kerbiq.config import SimParams as _SP
    from kerbiq.data.network import build_network

    _params = _SP.load(Path("../../config/params.yaml"))
    _G = build_network(_params)
    _kerb = build_kerb_inventory(_params, _G)
    _print_stats(_kerb)
