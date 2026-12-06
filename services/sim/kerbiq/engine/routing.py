"""Time-dependent shortest-path routing with time-bucketed cache."""

from __future__ import annotations

from typing import Any, Callable

import networkx as nx

from kerbiq.config import CongestionParams
from kerbiq.engine.congestion import bpr_travel_time
from kerbiq.engine.state import SimState
from kerbiq.engine.vehicle import EdgeKey


class RoutingCache:
    """Cache shortest-path results keyed by (src, dst, time_bucket)."""

    def __init__(self, bucket_s: int) -> None:
        self.bucket_s = bucket_s
        self._cache: dict[tuple[int, int, int], list[int]] = {}
        self.hits = 0
        self.misses = 0

    def _bucket(self, t: float) -> int:
        return int(t // self.bucket_s)

    def get(self, src: int, dst: int, t: float) -> list[int] | None:
        key = (src, dst, self._bucket(t))
        node_path = self._cache.get(key)
        if node_path is not None:
            self.hits += 1
            return list(node_path)
        self.misses += 1
        return None

    def set(self, src: int, dst: int, t: float, node_path: list[int]) -> None:
        self._cache[(src, dst, self._bucket(t))] = list(node_path)


def _weight_fn(
    state: SimState, cfg: CongestionParams, t: float,
) -> Callable[[int, int, dict[str, Any]], float]:
    def w(u: int, v: int, data: dict[str, Any]) -> float:
        key = (u, v, int(data.get("key", 0)))
        edge = state.edges.get(key)
        if edge is None:
            return float(data.get("length", 1.0)) / 5.0
        return bpr_travel_time(edge, t, cfg)
    return w


def node_path_to_edges(G: nx.MultiDiGraph, node_path: list[int]) -> list[EdgeKey]:
    """Convert a node path into a list of concrete edge keys."""
    edges: list[EdgeKey] = []
    for u, v in zip(node_path[:-1], node_path[1:]):
        # Pick the lowest-weight parallel edge by length
        candidates = G[u][v]
        best_key = min(candidates, key=lambda k: candidates[k].get("length", float("inf")))
        edges.append((int(u), int(v), int(best_key)))
    return edges


def shortest_path(
    G: nx.MultiDiGraph,
    state: SimState,
    cfg: CongestionParams,
    src: int,
    dst: int,
    t: float,
    cache: RoutingCache,
) -> list[EdgeKey]:
    """Return a list of edge keys from src to dst at time t."""
    cached = cache.get(src, dst, t)
    if cached is not None:
        return node_path_to_edges(G, cached)
    try:
        node_path = nx.shortest_path(G, source=src, target=dst, weight=_weight_fn(state, cfg, t))
    except nx.NetworkXNoPath:
        return []
    cache.set(src, dst, t, node_path)
    return node_path_to_edges(G, node_path)
