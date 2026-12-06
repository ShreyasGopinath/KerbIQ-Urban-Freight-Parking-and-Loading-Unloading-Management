"""Bay-level event logging and occupancy-interval reconstruction."""

from __future__ import annotations

from collections import defaultdict

import pandas as pd

from kerbiq.api.routes_replay import occupancy_intervals, stop_intervals
from kerbiq.engine.engine import Simulation
from kerbiq.engine.state import bay_capacity
from kerbiq.policies.baseline import P0Baseline
from tests.engine_fixture import make_graph, make_params, make_state, make_vehicles


def _events() -> tuple[pd.DataFrame, dict[str, int]]:
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=42)
    for v in make_vehicles(10):
        state.vehicles[v.id] = v
    Simulation(G, state, params, P0Baseline()).run()
    caps = {b.bay_id: bay_capacity(b) for b in state.bays.values()}
    return pd.DataFrame(state.event_log), caps


def test_legal_park_events_carry_bay_id() -> None:
    """Regression: PARK_START/PARK_END for legal parking must log the bay."""
    df, caps = _events()
    legal = df[(df["event"].isin([4, 5])) & (df["mode"] == "legal")]
    assert len(legal) > 0
    assert legal["bay_id"].isin(list(caps)).all()
    other = df[(df["event"].isin([4, 5])) & (df["mode"] != "legal")]
    assert other["bay_id"].isna().all()


def test_intervals_conserve_capacity_and_time() -> None:
    df, caps = _events()
    bays, vids, t0s, t1s = occupancy_intervals(df, sim_end_s=3600.0)
    assert len(bays) == int(((df["event"] == 4) & (df["mode"] == "legal")).sum())
    assert all(t1 >= t0 for t0, t1 in zip(t0s, t1s))
    assert len(set(vids)) == len(vids)  # one legal stay per vehicle here
    # Concurrent occupancy per bay never exceeds its capacity.
    edges: dict[str, list[tuple[float, int]]] = defaultdict(list)
    for b, t0, t1 in zip(bays, t0s, t1s):
        edges[b] += [(t0, 1), (t1, -1)]
    for b, evs in edges.items():
        occ = 0
        for _, d in sorted(evs, key=lambda e: (e[0], e[1])):
            occ += d
            assert 0 <= occ <= caps[b]


def test_open_interval_closed_at_sim_end() -> None:
    df = pd.DataFrame([
        {"t": 10.0, "event": 4, "vehicle_id": 1, "mode": "legal", "bay_id": "a"},
        {"t": 20.0, "event": 4, "vehicle_id": 2, "mode": "footpath", "bay_id": None},
        {"t": 30.0, "event": 5, "vehicle_id": 2, "mode": "footpath", "bay_id": None},
    ])
    assert occupancy_intervals(df, 99.0) == (["a"], [1], [10.0], [99.0])


def test_runs_without_bay_column_yield_nothing() -> None:
    df = pd.DataFrame([{"t": 1.0, "event": 4, "vehicle_id": 1, "mode": "legal"}])
    assert occupancy_intervals(df, 10.0) == ([], [], [], [])


def test_stop_intervals_cover_every_park_and_never_overlap_per_vehicle() -> None:
    """Conservation: one stop per PARK_START; a vehicle is never in two stops at once."""
    df, _caps = _events()
    stops = stop_intervals(df, sim_end_s=3600.0)
    assert len(stops) == int((df["event"] == 4).sum())
    assert {s.mode for s in stops} <= {"legal", "double", "footpath"}
    by_vid: dict[int, list[tuple[float, float]]] = defaultdict(list)
    for s in stops:
        assert s.t_end >= s.t_start
        assert (s.bay_id is not None) == (s.mode == "legal")
        by_vid[s.vehicle_id].append((s.t_start, s.t_end))
    for spans in by_vid.values():
        spans.sort()
        for (_a0, a1), (b0, _b1) in zip(spans, spans[1:]):
            assert b0 >= a1
    starts = [s.t_start for s in stops]
    assert starts == sorted(starts)  # time monotonic


def test_stop_intervals_keep_illegal_modes() -> None:
    df = pd.DataFrame([
        {"t": 5.0, "event": 4, "vehicle_id": 7, "mode": "double", "bay_id": None},
        {"t": 9.0, "event": 5, "vehicle_id": 7, "mode": "double", "bay_id": None},
        {"t": 6.0, "event": 4, "vehicle_id": 8, "mode": "footpath", "bay_id": None},
    ])
    stops = stop_intervals(df, 50.0)
    assert [(s.vehicle_id, s.mode, s.t_start, s.t_end) for s in stops] == [
        (7, "double", 5.0, 9.0), (8, "footpath", 6.0, 50.0),
    ]
