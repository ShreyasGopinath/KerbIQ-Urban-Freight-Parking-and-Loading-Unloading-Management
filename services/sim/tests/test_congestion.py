"""BPR monotonicity + blockage effect on effective capacity and travel time."""

from __future__ import annotations

from kerbiq.config import CongestionParams
from kerbiq.engine.congestion import bpr_travel_time, effective_capacity
from kerbiq.engine.state import EdgeState


def _make_edge(c_base: float = 600.0) -> EdgeState:
    return EdgeState(
        key=(1, 2, 0), length_m=100.0, speed_kmh=20.0, lanes=1,
        c_base_veh_h=c_base, highway="residential",
        t0_s=100.0 / (20.0 * 1000 / 3600),
    )


def test_bpr_monotonic_in_flow() -> None:
    cfg = CongestionParams(background_flow_tod=[0.0, 0.0, 0.0])
    e = _make_edge()
    ts = []
    for v in [0.0, 100.0, 300.0, 600.0]:
        e.v_est_veh_h = v
        ts.append(bpr_travel_time(e, 7200.0, cfg))
    for a, b in zip(ts, ts[1:]):
        assert b >= a


def test_blockage_reduces_capacity() -> None:
    cfg = CongestionParams()
    e = _make_edge(c_base=1000.0)
    c0 = effective_capacity(e, cfg)
    e.dp_blockage = 0.5
    c1 = effective_capacity(e, cfg)
    assert c1 < c0


def test_blockage_increases_travel_time() -> None:
    cfg = CongestionParams(background_flow_tod=[0.0, 0.0, 0.0])
    e = _make_edge(c_base=1000.0)
    e.v_est_veh_h = 400.0
    t0 = bpr_travel_time(e, 7200.0, cfg)
    e.dp_blockage = 0.5
    t1 = bpr_travel_time(e, 7200.0, cfg)
    assert t1 > t0


def test_blockage_capped() -> None:
    cfg = CongestionParams(blockage_cap=0.9)
    e = _make_edge(c_base=1000.0)
    e.dp_blockage = 5.0  # way above 1
    c = effective_capacity(e, cfg)
    assert c >= 1000.0 * 0.1 - 1.0  # capped at 90% reduction


def test_enforcement_tick_scales_with_duration() -> None:
    """Fines expected over a fixed dwell should be comparable regardless of tick size."""
    from kerbiq.engine.engine import Simulation
    from kerbiq.engine.vehicle import VehicleState
    from kerbiq.policies.baseline import P0Baseline
    from tests.engine_fixture import make_graph, make_params, make_state, make_vehicles

    def _run_fines(tick_s: int, n_trials: int = 200) -> float:
        total = 0.0
        for s in range(n_trials):
            G = make_graph()
            params = make_params()
            params.engine.enforcement_tick_s = tick_s
            params.enforcement.fine_probability_per_min = 0.05
            state = make_state(G, seed=s)
            v = make_vehicles(1)[0]
            v.state = VehicleState.PARKED_DOUBLE
            state.vehicles[v.id] = v
            sim = Simulation(G, state, params, P0Baseline())
            # Run only enforcement ticks for 20 minutes (1200 s)
            t = 0.0
            while t < 1200.0:
                sim._on_enforcement_tick(None)  # type: ignore[arg-type]
                t += tick_s
            total += v.fine_inr
        return total / n_trials

    mean_60 = _run_fines(60)
    mean_10 = _run_fines(10)
    assert abs(mean_60 - mean_10) / max(mean_60, 1.0) < 0.25


def test_background_flow_has_evening_bucket() -> None:
    from kerbiq.engine.congestion import background_flow_fraction

    tod = [0.1, 0.2, 0.3, 0.4]
    assert background_flow_fraction(7 * 3600, tod) == 0.1
    assert background_flow_fraction(12 * 3600, tod) == 0.2
    assert background_flow_fraction(16 * 3600, tod) == 0.3
    assert background_flow_fraction(20 * 3600, tod) == 0.4
    # 3-bucket configs keep the old behaviour after 18:00
    assert background_flow_fraction(20 * 3600, tod[:3]) == 0.3
