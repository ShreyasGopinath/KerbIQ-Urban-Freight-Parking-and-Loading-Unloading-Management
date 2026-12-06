"""Cruising adds distance to search_distance_m when retries are triggered."""

from __future__ import annotations

from kerbiq.engine.engine import Simulation
from kerbiq.policies.baseline import P0Baseline
from tests.engine_fixture import make_graph, make_params, make_state, make_vehicles


def test_cruise_increments_search_distance() -> None:
    G = make_graph()
    params = make_params()
    # Force cruise by disabling all legal bays (set capacity to 0)
    state = make_state(G, seed=3)
    for bay in state.bays.values():
        bay.capacity_by_class = {k: 0 for k in bay.capacity_by_class}
    for v in make_vehicles(5):
        state.vehicles[v.id] = v
    sim = Simulation(G, state, params, P0Baseline())
    sim.run()
    # At least one vehicle should have gone through cruising (since no bays available)
    any_cruise = any(v.search_distance_m > 0 for v in state.vehicles.values())
    assert any_cruise, "Expected at least one cruising event when all bays full"
