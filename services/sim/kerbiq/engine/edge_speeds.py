"""Per-edge speed-ratio recorder for map replay.

Modelling meaning
-----------------
The *speed ratio* of an edge is free-flow travel time divided by the BPR
travel time the engine would assign to a vehicle entering that edge at that
instant: ``t0 / t_bpr`` in (0, 1]. 1.0 means free flow; lower values mean
congestion from background flow, simulated delivery traffic (EMA flow) and
double-parking blockage.

It also records the modelled flow on each edge (veh/h): background flow
(``congestion.background_flow_tod`` share of base capacity) plus the
simulated delivery-vehicle EMA flow. The map uses it to scale ambient
background-traffic particles (densities are modelled; dot positions are not).

The recorder samples every ``engine.edge_speed_sample_s`` seconds of
simulated time and averages samples into the same bins as
``timeseries.parquet`` (``engine.timeseries_bin_s``).

It is *read-only*: it never mutates state, draws random numbers or pushes
events, so attaching it cannot change simulation results.

Known limitation: the engine's EMA flow estimate only updates on edge exit,
so an edge nobody traverses keeps its last estimate until the next exit.
Ratios on quiet edges are therefore piecewise-constant. Documented in
ASSUMPTIONS.md.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from kerbiq.config import SimParams
from kerbiq.engine.congestion import background_flow_fraction, bpr_travel_time_array
from kerbiq.engine.state import EdgeState
from kerbiq.engine.vehicle import EdgeKey


class EdgeSpeedRecorder:
    """Accumulates binned mean speed ratios for every network edge."""

    def __init__(self, edges: dict[EdgeKey, EdgeState], params: SimParams) -> None:
        eng = params.engine
        self._cfg = params.congestion
        self._t0 = float(eng.sim_start_s)
        self._t1 = float(eng.sim_end_s)
        self._bin_s = float(eng.timeseries_bin_s)
        self._sample_s = float(eng.edge_speed_sample_s)
        self._n_bins = int(np.ceil((self._t1 - self._t0) / self._bin_s))
        # Sorted for deterministic output order.
        self.keys: list[EdgeKey] = sorted(edges)
        self._edges = [edges[k] for k in self.keys]
        self._t0_s = np.array([e.t0_s for e in self._edges], dtype=float)
        self._c_base = np.array([e.c_base_veh_h for e in self._edges], dtype=float)
        self._sums = np.zeros((self._n_bins, len(self.keys)), dtype=float)
        # Modelled flow (veh/h) = background (TOD share x c_base) + simulated EMA flow.
        self._flow_sums = np.zeros((self._n_bins, len(self.keys)), dtype=float)
        self._counts = np.zeros(self._n_bins, dtype=int)
        self._next_t = self._t0

    def advance_to(self, t: float) -> None:
        """Take every sample whose time is <= t, using the current state.

        Called before the engine processes events at time ``t``, so a sample
        at time ``s`` reflects state after all events strictly before ``s``.
        """
        while self._next_t <= t and self._next_t < self._t1:
            self._sample(self._next_t)
            self._next_t += self._sample_s

    def finish(self) -> None:
        """Sample the remaining window with the final (frozen) state."""
        self.advance_to(self._t1)

    def _sample(self, t: float) -> None:
        v_est = np.fromiter((e.v_est_veh_h for e in self._edges), float, len(self._edges))
        dp = np.fromiter((e.dp_blockage for e in self._edges), float, len(self._edges))
        t_bpr = bpr_travel_time_array(self._t0_s, self._c_base, v_est, dp, t, self._cfg)
        ratio = np.divide(self._t0_s, t_bpr, out=np.ones_like(t_bpr), where=t_bpr > 0)
        b = min(int((t - self._t0) // self._bin_s), self._n_bins - 1)
        self._sums[b] += ratio
        self._flow_sums[b] += v_est + self._c_base * background_flow_fraction(
            t, self._cfg.background_flow_tod)
        self._counts[b] += 1

    def to_frame(self) -> pd.DataFrame:
        """One row per edge with ``speed_ratio`` and ``flow_veh_h`` lists (n_bins).

        Bins with no samples (only possible if sample_s > bin_s) are NaN.
        """
        with np.errstate(invalid="ignore", divide="ignore"):
            means = self._sums / self._counts[:, None]
            flows = self._flow_sums / self._counts[:, None]
        means[self._counts == 0] = np.nan
        flows[self._counts == 0] = np.nan
        cols = means.T.astype(np.float32)
        fcols = flows.T.astype(np.float32)
        return pd.DataFrame({
            "edge_u": [k[0] for k in self.keys],
            "edge_v": [k[1] for k in self.keys],
            "edge_key": [k[2] for k in self.keys],
            "speed_ratio": [row.tolist() for row in cols],
            "flow_veh_h": [row.tolist() for row in fcols],
        })


__all__ = ["EdgeSpeedRecorder"]
