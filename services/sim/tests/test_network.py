"""Tests for network capacity imputation using synthetic graph (no OSM calls)."""

from __future__ import annotations

import networkx as nx

from kerbiq.config import NetworkParams
from kerbiq.data.network import _impute_edge_attrs


def _minimal_net_params() -> NetworkParams:
    return NetworkParams(
        study_centre_lat=12.985,
        study_centre_lon=77.610,
        study_radius_m=700,
        highway_speed_kmh={"secondary": 30, "residential": 20, "service": 15, "tertiary": 25},
        highway_lanes_default={"secondary": 2, "residential": 1, "service": 1, "tertiary": 2},
        highway_base_cap_veh_h_per_lane={
            "secondary": 900, "residential": 400, "service": 300, "tertiary": 750
        },
    )


def test_capacity_imputed_correctly(synthetic_graph: nx.MultiDiGraph) -> None:
    net = _minimal_net_params()
    G = _impute_edge_attrs(synthetic_graph, net)
    for u, v, data in G.edges(data=True):
        hw = data.get("highway", "residential")
        lanes = data["lanes_int"]
        expected_cap = net.highway_base_cap_veh_h_per_lane.get(hw, 400.0) * lanes
        assert abs(data["capacity_veh_h"] - expected_cap) < 0.01


def test_secondary_has_two_lanes(synthetic_graph: nx.MultiDiGraph) -> None:
    net = _minimal_net_params()
    G = _impute_edge_attrs(synthetic_graph, net)
    for u, v, data in G.edges(data=True):
        if data.get("highway") == "secondary":
            assert data["lanes_int"] == 2
            assert data["speed_kmh"] == 30.0


def test_unknown_highway_falls_back_to_residential(synthetic_graph: nx.MultiDiGraph) -> None:
    net = _minimal_net_params()
    # Inject an edge with unknown highway type
    u, v = list(synthetic_graph.edges())[0][:2]
    synthetic_graph[u][v][0]["highway"] = "living_street"
    G = _impute_edge_attrs(synthetic_graph, net)
    for _u, _v, data in G.edges(data=True):
        if data.get("highway") == "living_street":
            # Should fall back to residential defaults
            assert data["lanes_int"] == net.highway_lanes_default.get("residential", 1)
            assert data["speed_kmh"] == net.highway_speed_kmh.get("residential", 20.0)
