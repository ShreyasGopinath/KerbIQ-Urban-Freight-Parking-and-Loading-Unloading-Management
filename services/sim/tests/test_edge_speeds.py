"""Edge speed-ratio recorder: equation parity, read-only guarantee, shape."""

from __future__ import annotations

import numpy as np

from kerbiq.engine.congestion import bpr_travel_time, bpr_travel_time_array
from kerbiq.engine.engine import Simulation
from kerbiq.engine.kpis import compute_kpis
from kerbiq.engine.state import EdgeState
from kerbiq.policies.baseline import P0Baseline
from tests.engine_fixture import make_graph, make_params, make_state, make_vehicles


def _run(record: bool) -> tuple[Simulation, dict[str, object], list[dict[str, object]]]:
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=11)
    for v in make_vehicles(8):
        state.vehicles[v.id] = v
    sim = Simulation(G, state, params, P0Baseline(), record_edge_speeds=record)
    sim.run()
    return sim, compute_kpis(state, params), state.event_log


def test_vectorised_bpr_matches_scalar() -> None:
    cfg = make_params().congestion
    edges = [
        EdgeState(key=(1, 2, 0), length_m=100, speed_kmh=20, lanes=1, c_base_veh_h=400,
                  highway="residential", t0_s=18.0, v_est_veh_h=v, dp_blockage=b)
        for v, b in [(0.0, 0.0), (250.0, 0.35), (900.0, 1.4), (40.0, 0.6)]
    ]
    for t in (100.0, 40_000.0, 60_000.0):
        scalar = np.array([bpr_travel_time(e, t, cfg) for e in edges])
        vec = bpr_travel_time_array(
            np.array([e.t0_s for e in edges]), np.array([e.c_base_veh_h for e in edges]),
            np.array([e.v_est_veh_h for e in edges]), np.array([e.dp_blockage for e in edges]),
            t, cfg,
        )
        np.testing.assert_allclose(vec, scalar, rtol=1e-12)


def test_recorder_does_not_change_results() -> None:
    """Regression: attaching the observer must leave KPIs and events identical."""
    _, k_on, ev_on = _run(record=True)
    _, k_off, ev_off = _run(record=False)
    assert k_on == k_off
    assert ev_on == ev_off


def test_recorder_output_shape_and_range() -> None:
    sim, _, _ = _run(record=True)
    assert sim.edge_speeds is not None
    df = sim.edge_speeds.to_frame()
    p = make_params().engine
    n_bins = int(np.ceil((p.sim_end_s - p.sim_start_s) / p.timeseries_bin_s))
    assert len(df) == 4  # ring graph edges
    assert {"edge_u", "edge_v", "edge_key", "speed_ratio", "flow_veh_h"} <= set(df.columns)
    ratios = np.stack(df["speed_ratio"].to_numpy())
    assert ratios.shape == (4, n_bins)
    assert np.all(ratios > 0) and np.all(ratios <= 1.0 + 1e-6)


def test_recorder_sees_double_parking_blockage() -> None:
    """A blocked edge must record a lower ratio than the identical unblocked edge."""
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=1)
    state.edges[(1, 2, 0)].dp_blockage = 0.6
    sim = Simulation(G, state, params, P0Baseline())
    sim.run()
    assert sim.edge_speeds is not None
    df = sim.edge_speeds.to_frame().set_index(["edge_u", "edge_v"])
    blocked = float(np.mean(df.loc[(1, 2), "speed_ratio"]))
    free = float(np.mean(df.loc[(2, 3), "speed_ratio"]))
    assert blocked < free


def test_recorded_flow_includes_background_share_of_capacity() -> None:
    """Flow >= background share x base capacity (ring edges: 400 veh/h, share 0.3)."""
    sim, _, _ = _run(record=True)
    assert sim.edge_speeds is not None
    flows = np.stack(sim.edge_speeds.to_frame()["flow_veh_h"].to_numpy())
    assert np.all(flows >= 0.3 * 400 - 1e-3)
    assert np.isfinite(flows).all()
