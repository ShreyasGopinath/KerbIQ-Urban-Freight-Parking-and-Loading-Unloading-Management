"""I/O schema tests: verify trajectories.parquet and events.parquet structure.

These tests run a minimal simulation, write outputs to a temp directory,
and assert that the produced parquet files contain the required columns.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

import pandas as pd

from kerbiq.engine.engine import Simulation
from kerbiq.engine.io import write_outputs
from kerbiq.engine.kpis import build_timeseries, compute_kpis
from kerbiq.engine.scenario import Scenario, build_scenario_card
from kerbiq.policies.baseline import P0Baseline
from tests.engine_fixture import make_graph, make_params, make_state, make_vehicles


def _run_and_write(seed: int = 1, n_veh: int = 3) -> Path:
    """Run a mini simulation and write outputs; return the output directory."""
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=seed)
    for v in make_vehicles(n_veh):
        state.vehicles[v.id] = v
    sim = Simulation(G, state, params, P0Baseline())
    sim.run()

    tmp = Path(tempfile.mkdtemp())
    kpis = compute_kpis(state, params)
    ts = build_timeseries(state, params)
    card = build_scenario_card(
        Scenario(name="test", policy="baseline"),
        seed=seed,
        params_dict=params.model_dump(),
        start_ts="2026-01-01T00:00:00+00:00",
        wall_time_s=0.0,
    )
    write_outputs(tmp, kpis, state.event_log, ts, state.trajectory_log, card)
    return tmp


def test_trajectories_has_vehicle_class_column() -> None:
    out = _run_and_write()
    df = pd.read_parquet(out / "trajectories.parquet")
    assert "vehicle_class" in df.columns, "trajectories.parquet missing 'vehicle_class'"


def test_trajectories_has_poi_id_column() -> None:
    out = _run_and_write()
    df = pd.read_parquet(out / "trajectories.parquet")
    assert "poi_id" in df.columns, "trajectories.parquet missing 'poi_id'"


def test_trajectories_has_required_list_columns() -> None:
    out = _run_and_write()
    df = pd.read_parquet(out / "trajectories.parquet")
    for col in ("t_s", "x", "y", "state"):
        assert col in df.columns, f"trajectories.parquet missing '{col}'"


def test_trajectories_non_empty() -> None:
    out = _run_and_write()
    df = pd.read_parquet(out / "trajectories.parquet")
    assert len(df) > 0, "trajectories.parquet is empty after a run with vehicles"


def test_trajectories_vehicle_class_values_valid() -> None:
    out = _run_and_write()
    df = pd.read_parquet(out / "trajectories.parquet")
    valid_classes = {"handcart", "cargobike", "goods3w", "lcv", "mcv"}
    for cls in df["vehicle_class"]:
        assert cls in valid_classes, f"Unexpected vehicle_class: {cls!r}"


def test_events_parquet_has_consistent_schema() -> None:
    out = _run_and_write()
    df = pd.read_parquet(out / "events.parquet")
    for col in ("t", "event", "vehicle_id"):
        assert col in df.columns, f"events.parquet missing '{col}'"


def test_scenario_card_has_required_keys() -> None:
    import json
    out = _run_and_write()
    card = json.loads((out / "scenario_card.json").read_text())
    for key in ("scenario_name", "policy", "seed", "config_sha256", "git_sha"):
        assert key in card, f"scenario_card.json missing '{key}'"


def test_kpis_json_serialisable() -> None:
    """kpis.json must be valid JSON (all values JSON-serialisable)."""
    import json
    out = _run_and_write()
    kpis = json.loads((out / "kpis.json").read_text())
    assert "n_vehicles_served" in kpis
    assert "utilisation_by_hour" in kpis
