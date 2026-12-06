"""BPR travel-time with double-parking blockage and background flow."""

from __future__ import annotations

import math

import numpy as np

from kerbiq.config import CongestionParams
from kerbiq.engine.state import EdgeState


def background_flow_fraction(t_s: float, tod_multipliers: list[float]) -> float:
    """Background-flow fraction of c_base at time t.

    Buckets: 06-10, 10-14, 14-18, 18-22 (indices 0..3). Times past the last
    configured bucket use the last value (so 3-value configs keep their old
    behaviour); an empty list means 0.3.
    """
    if not tod_multipliers:
        return 0.3
    hour = t_s / 3600.0
    idx = 0 if hour < 10 else 1 if hour < 14 else 2 if hour < 18 else 3
    return tod_multipliers[min(idx, len(tod_multipliers) - 1)]


def effective_capacity(edge: EdgeState, cfg: CongestionParams) -> float:
    """c_eff = c_base * (1 - min(blockage, cap))."""
    blockage = min(edge.dp_blockage, cfg.blockage_cap)
    return max(edge.c_base_veh_h * (1.0 - blockage), 1.0)


def bpr_travel_time(
    edge: EdgeState, t_s: float, cfg: CongestionParams,
) -> float:
    """Return travel time (s) for the edge under current state."""
    v_bg = edge.c_base_veh_h * background_flow_fraction(t_s, cfg.background_flow_tod)
    v_total = edge.v_est_veh_h + v_bg
    c_eff = effective_capacity(edge, cfg)
    ratio = v_total / c_eff
    return float(edge.t0_s * (1.0 + cfg.bpr_alpha * ratio ** cfg.bpr_beta))


def bpr_travel_time_array(
    t0_s: np.ndarray,
    c_base_veh_h: np.ndarray,
    v_est_veh_h: np.ndarray,
    dp_blockage: np.ndarray,
    t_s: float,
    cfg: CongestionParams,
) -> np.ndarray:
    """Vectorised twin of :func:`bpr_travel_time` over many edges at one instant.

    Used only for output sampling (per-edge speed ratios for replay); it must
    stay numerically identical to the scalar form, which drives the model.
    A unit test pins the two together.
    """
    frac = background_flow_fraction(t_s, cfg.background_flow_tod)
    c_eff = np.maximum(c_base_veh_h * (1.0 - np.minimum(dp_blockage, cfg.blockage_cap)), 1.0)
    ratio = (v_est_veh_h + c_base_veh_h * frac) / c_eff
    return np.asarray(t0_s * (1.0 + cfg.bpr_alpha * ratio ** cfg.bpr_beta), dtype=float)


def update_ema_flow(edge: EdgeState, t_exit_s: float, tau_s: float) -> None:
    """Update per-edge EMA flow on an EDGE_EXIT event."""
    if edge.last_exit_t < 0:
        edge.last_exit_t = t_exit_s
        return
    dt = max(t_exit_s - edge.last_exit_t, 0.1)
    k = 1.0 - math.exp(-dt / tau_s)
    inst_flow_veh_h = 3600.0 / dt
    edge.v_est_veh_h = (1.0 - k) * edge.v_est_veh_h + k * inst_flow_veh_h
    edge.last_exit_t = t_exit_s


def add_blockage(edge: EdgeState, factor: float) -> None:
    edge.dp_count += 1
    edge.dp_blockage += factor


def remove_blockage(edge: EdgeState, factor: float) -> None:
    edge.dp_count = max(0, edge.dp_count - 1)
    edge.dp_blockage = max(0.0, edge.dp_blockage - factor)
