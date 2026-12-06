"""Conservation invariants: capacity, non-overlap, time monotonicity, search time."""

from __future__ import annotations

from kerbiq.engine.engine import Simulation
from kerbiq.engine.state import bay_capacity
from kerbiq.policies.baseline import P0Baseline
from tests.engine_fixture import make_graph, make_params, make_state, make_vehicles


def test_bay_occupancy_never_exceeds_capacity() -> None:
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=42)
    for v in make_vehicles(10):
        state.vehicles[v.id] = v
    sim = Simulation(G, state, params, P0Baseline())
    sim.run()
    for bay in state.bays.values():
        assert len(bay.occupants) <= bay_capacity(bay)


def test_time_monotonic_per_vehicle() -> None:
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=42)
    for v in make_vehicles(5):
        state.vehicles[v.id] = v
    sim = Simulation(G, state, params, P0Baseline())
    sim.run()
    by_vehicle: dict[int, list[float]] = {}
    for row in state.event_log:
        by_vehicle.setdefault(row["vehicle_id"], []).append(row["t"])
    for times in by_vehicle.values():
        for a, b in zip(times, times[1:]):
            assert b >= a


def test_vehicle_never_in_two_bays() -> None:
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=42)
    for v in make_vehicles(10):
        state.vehicles[v.id] = v
    sim = Simulation(G, state, params, P0Baseline())
    sim.run()
    # After the sim, each bay's occupants list should have unique vehicle ids
    seen: set[int] = set()
    for bay in state.bays.values():
        for vid in bay.occupants:
            assert vid not in seen
            seen.add(vid)


def test_wait_s_accumulates_during_cruise() -> None:
    """When no bay is available, vehicles cruise and wait_s must increase."""
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=3)
    # Zero all bay capacity so the choice model always selects cruise/double
    for bay in state.bays.values():
        bay.capacity_by_class = {k: 0 for k in bay.capacity_by_class}
    for v in make_vehicles(5):
        state.vehicles[v.id] = v
    sim = Simulation(G, state, params, P0Baseline())
    sim.run()
    # Vehicles that accumulated search distance cruised; they must also have wait_s > 0
    cruisers = [v for v in state.vehicles.values() if v.search_distance_m > 0]
    assert cruisers, "Expected cruising vehicles when all bays are full"
    assert all(v.wait_s > 0 for v in cruisers), (
        "Every cruising vehicle must have wait_s > 0"
    )
