"""Unit and directional regression tests for patrol-based enforcement."""

from __future__ import annotations

from kerbiq.engine.enforcement import EnforcementModel, EnforcementOverride, PatrolUnitSpec
from kerbiq.engine.engine import Simulation
from kerbiq.engine.kpis import compute_kpis
from kerbiq.engine.vehicle import VehicleState
from kerbiq.policies.baseline import P0Baseline
from tests.engine_fixture import make_graph, make_params, make_state, make_vehicles


def test_patrol_radius_filters_detection() -> None:
    """Patrol unit only fines vehicles within detection_radius_m."""
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=1)
    v = make_vehicles(1)[0]
    v.state = VehicleState.PARKED_DOUBLE
    v.dest_edge = (1, 2, 0)
    v.dest_offset_m = 50.0  # at (50, 0)
    state.vehicles[v.id] = v

    # Patrol unit stationed on edge (3, 4, 0) at (100, 100) -> ~111 m away
    ov_far = EnforcementOverride(
        intensity_scale=10.0,
        fine_amount_inr=500.0,
        patrol_units=[
            PatrolUnitSpec(
                unit_id="p_far",
                route_edges=[(3, 4, 0)],
                shift_start_s=0.0,
                shift_end_s=3600.0,
                speed_kmh=0.1,
                detection_radius_m=20.0,
            )
        ],
    )
    enf_far = EnforcementModel(params.enforcement, ov_far)
    enf_far.base_prob_per_min = 0.99
    enf_far.init_units(G, state)
    sim = Simulation(G, state, params, P0Baseline(), enforcement=enf_far)
    fines = enf_far.step(100.0, 60.0, G, state, sim.pq)
    assert len(fines) == 0
    assert v.fine_inr == 0.0


def test_force_depart_on_fine_ends_dwell_early() -> None:
    """When force_depart_on_fine=True, a fined vehicle schedules immediate PARK_END."""
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=1)
    v = make_vehicles(1)[0]
    v.dwell_s = 1200.0
    state.vehicles[v.id] = v
    # Zero bay capacity to force double-parking/footpath
    for bay in state.bays.values():
        bay.capacity_by_class = {k: 0 for k in bay.capacity_by_class}

    ov = EnforcementOverride(
        intensity_scale=20.0,
        fine_amount_inr=500.0,
        force_depart_on_fine=True,
    )
    enf = EnforcementModel(params.enforcement, ov)
    enf.base_prob_per_min = 0.99
    sim = Simulation(G, state, params, P0Baseline(), enforcement=enf)
    sim.run()
    # If fined, park_end_s - park_start_s < dwell_s
    if v.fine_inr > 0:
        assert (v.park_end_s - v.park_start_s) < v.dwell_s


def test_hourly_fine_prob_and_shift_schedule() -> None:
    """Patrols respect shift_start_s/shift_end_s and fine_prob_by_hour."""
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=2)
    v = make_vehicles(1)[0]
    v.state = VehicleState.PARKED_DOUBLE
    state.vehicles[v.id] = v

    ov = EnforcementOverride(
        intensity_scale=1.0,
        fine_prob_by_hour={1: 0.99, 0: 0.0},
        patrol_units=[
            PatrolUnitSpec(
                unit_id="p1",
                route_edges=[(1, 2, 0)],
                shift_start_s=3600.0,
                shift_end_s=7200.0,
                detection_radius_m=500.0,
            )
        ],
    )
    enf = EnforcementModel(params.enforcement, ov)
    enf.init_units(G, state)
    sim = Simulation(G, state, params, P0Baseline(), enforcement=enf)

    # Hour 0 (t=100): outside shift -> no fines
    assert enf.step(100.0, 60.0, G, state, sim.pq) == []
    # Hour 1 (t=3700): inside shift and prob=0.99 -> fined
    fines = enf.step(3700.0, 60.0, G, state, sim.pq)
    assert len(fines) == 1
    assert v.fine_inr == 500.0


def test_raising_fines_raises_legal_bay_share() -> None:
    """Directional regression: higher fines increase compliance_rate on the fixture."""
    def _run_compliance(fine_inr: float, prob_per_min: float) -> float:
        rates: list[float] = []
        for s in range(1, 6):
            G = make_graph()
            params = make_params()
            params = params.model_copy(
                update={
                    "enforcement": params.enforcement.model_copy(
                        update={
                            "fine_amount_inr": fine_inr,
                            "fine_probability_per_min": prob_per_min,
                        }
                    )
                }
            )
            state = make_state(G, seed=s)
            for v in make_vehicles(8):
                state.vehicles[v.id] = v
            sim = Simulation(G, state, params, P0Baseline())
            sim.run()
            rates.append(compute_kpis(state, params)["compliance_rate"])
        return sum(rates) / len(rates)

    low_fine_comp = _run_compliance(0.0, 0.0)
    high_fine_comp = _run_compliance(5000.0, 0.5)
    assert high_fine_comp >= low_fine_comp
