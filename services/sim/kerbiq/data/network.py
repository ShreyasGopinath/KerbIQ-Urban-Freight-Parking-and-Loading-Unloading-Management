"""Download, project, and cache the OSM drivable network for the study area.

Offline-safe: if the cache file exists, no network calls are made.
"""

from __future__ import annotations

from pathlib import Path

import networkx as nx
import osmnx as ox

from kerbiq.config import NetworkParams, SimParams

CACHE_GRAPHML = Path("data/processed/network.graphml")
CACHE_EDGES = Path("data/processed/network_edges.geojson")
CACHE_NODES = Path("data/processed/network_nodes.geojson")

_FALLBACK_HIGHWAY = "residential"


def _impute_edge_attrs(
    G: nx.MultiDiGraph,
    net: NetworkParams,
) -> nx.MultiDiGraph:
    """Add speed_kmh, lanes_int, and capacity_veh_h to every edge in-place."""
    speeds = net.highway_speed_kmh
    lanes_def = net.highway_lanes_default
    caps = net.highway_base_cap_veh_h_per_lane

    for _u, _v, data in G.edges(data=True):
        hw = data.get("highway", _FALLBACK_HIGHWAY)
        if isinstance(hw, list):
            hw = hw[0]

        # speed
        speed = speeds.get(hw) or speeds.get(_FALLBACK_HIGHWAY, 20.0)
        data["speed_kmh"] = float(speed)

        # lanes
        raw_lanes = data.get("lanes")
        if raw_lanes is None:
            lanes = lanes_def.get(hw) or lanes_def.get(_FALLBACK_HIGHWAY, 1)
        else:
            try:
                lanes = int(raw_lanes) if not isinstance(raw_lanes, list) else int(raw_lanes[0])
            except (ValueError, TypeError):
                lanes = lanes_def.get(hw) or lanes_def.get(_FALLBACK_HIGHWAY, 1)
        lanes = max(1, lanes)
        data["lanes_int"] = lanes

        # capacity
        base = caps.get(hw) or caps.get(_FALLBACK_HIGHWAY, 400.0)
        data["capacity_veh_h"] = float(base * lanes)

    return G


def build_network(
    params: SimParams,
    *,
    force: bool = False,
    cache_dir: Path | None = None,
) -> nx.MultiDiGraph:
    """Return the projected MultiDiGraph for the study area.

    If the cache file exists (and force=False), loads from disk — no OSM call.
    """
    if cache_dir is not None:
        graphml_path = cache_dir / "network.graphml"
        edges_path = cache_dir / "network_edges.geojson"
        nodes_path = cache_dir / "network_nodes.geojson"
    else:
        graphml_path = CACHE_GRAPHML
        edges_path = CACHE_EDGES
        nodes_path = CACHE_NODES

    graphml_path.parent.mkdir(parents=True, exist_ok=True)

    if graphml_path.exists() and not force:
        G: nx.MultiDiGraph = ox.load_graphml(graphml_path)
        return G

    net = params.network
    G = ox.graph_from_point(
        (net.study_centre_lat, net.study_centre_lon),
        dist=int(net.study_radius_m),
        network_type="drive",
        retain_all=False,
    )
    G = ox.project_graph(G, to_crs=net.crs)
    if not G.graph.get("simplified", False):
        G = ox.simplify_graph(G)
    G = _impute_edge_attrs(G, net)

    ox.save_graphml(G, graphml_path)

    # WGS84 GeoJSON exports for the preview map
    nodes_gdf, edges_gdf = ox.graph_to_gdfs(G)
    nodes_wgs = nodes_gdf.to_crs("EPSG:4326")
    edges_wgs = edges_gdf.to_crs("EPSG:4326")

    # Serialise only JSON-safe columns
    _safe_cols_edges = [
        "geometry", "highway", "length", "speed_kmh", "lanes_int", "capacity_veh_h", "oneway"
    ]
    _safe_cols_nodes = ["geometry", "osmid"]

    edges_export = edges_wgs[[c for c in _safe_cols_edges if c in edges_wgs.columns]]
    nodes_export = nodes_wgs[[c for c in _safe_cols_nodes if c in nodes_wgs.columns]]

    edges_export.to_file(edges_path, driver="GeoJSON")
    nodes_export.to_file(nodes_path, driver="GeoJSON")

    return G


def _print_stats(G: nx.MultiDiGraph) -> None:
    n_edges = G.number_of_edges()
    n_nodes = G.number_of_nodes()
    print(f"Network  |  nodes: {n_nodes}  edges: {n_edges}")


if __name__ == "__main__":
    from kerbiq.config import SimParams as _SP

    _params = _SP.load(Path("../../config/params.yaml"))
    _G = build_network(_params)
    _print_stats(_G)
