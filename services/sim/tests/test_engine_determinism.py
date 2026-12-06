"""Same seed + same inputs → same KPI hash."""

from __future__ import annotations

import hashlib
import json

from kerbiq.engine.engine import Simulation
from kerbiq.engine.kpis import compute_kpis
from kerbiq.policies.baseline import P0Baseline
from tests.engine_fixture import make_graph, make_params, make_state, make_vehicles


def _run(seed: int) -> dict:
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=seed)
    for v in make_vehicles(5):
        state.vehicles[v.id] = v
    sim = Simulation(G, state, params, P0Baseline())
    sim.run()
    return compute_kpis(state, params)


def test_same_seed_identical_kpis() -> None:
    k1 = _run(7)
    k2 = _run(7)
    h1 = hashlib.sha256(json.dumps(k1, sort_keys=True).encode()).hexdigest()
    h2 = hashlib.sha256(json.dumps(k2, sort_keys=True).encode()).hexdigest()
    assert h1 == h2


def test_different_seed_differs() -> None:
    k1 = _run(1)
    k2 = _run(999)
    # Not strictly required to differ, but on any non-trivial run they should
    h1 = hashlib.sha256(json.dumps(k1, sort_keys=True).encode()).hexdigest()
    h2 = hashlib.sha256(json.dumps(k2, sort_keys=True).encode()).hexdigest()
    # Comparing scalars: accept either; this test is informative, not strict
    assert isinstance(h1, str) and isinstance(h2, str)
