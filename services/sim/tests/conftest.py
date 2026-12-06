"""Shared pytest fixtures — synthetic graph, no OSM calls."""

from __future__ import annotations

import os

import networkx as nx
import pytest
from shapely.geometry import LineString, Point

# API tests use empty temporary run dirs: don't unpack the demo snapshot into them.
os.environ.setdefault("KERBIQ_UNPACK_DEMO", "0")
# Sign-in off unless a test enables it (tests/test_auth.py), whatever the developer's shell exports.
for _k in ("KERBIQ_AUTH_USER", "KERBIQ_AUTH_PASSWORD_HASH", "KERBIQ_AUTH_SECRET"):
    os.environ.pop(_k, None)


def _make_graph() -> nx.MultiDiGraph:
    """4-node, 4-edge projected MultiDiGraph (fake UTM 43N coordinates)."""
    G = nx.MultiDiGraph()
    G.graph["crs"] = "EPSG:32643"

    # Nodes at rough Commercial Street coordinates in UTM 43N (metres)
    nodes = {
        1: (770_000.0, 1_432_000.0),
        2: (770_100.0, 1_432_000.0),
        3: (770_100.0, 1_432_100.0),
        4: (770_000.0, 1_432_100.0),
    }
    for nid, (x, y) in nodes.items():
        G.add_node(nid, x=x, y=y, osmid=nid, geometry=Point(x, y))

    # Edges
    edges = [
        (1, 2, {"highway": "secondary", "length": 100.0, "oneway": False,
                "geometry": LineString([nodes[1], nodes[2]])}),
        (2, 3, {"highway": "residential", "length": 100.0, "oneway": False,
                "geometry": LineString([nodes[2], nodes[3]])}),
        (3, 4, {"highway": "tertiary", "length": 100.0, "oneway": False,
                "geometry": LineString([nodes[3], nodes[4]])}),
        (4, 1, {"highway": "service", "length": 100.0, "oneway": False,
                "geometry": LineString([nodes[4], nodes[1]])}),
    ]
    for u, v, data in edges:
        G.add_edge(u, v, **data)

    return G


@pytest.fixture()
def synthetic_graph() -> nx.MultiDiGraph:
    return _make_graph()
