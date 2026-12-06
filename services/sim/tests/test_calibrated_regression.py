"""Regression tests pinning calibrated parameters and key calibrated outputs."""

from __future__ import annotations

from pathlib import Path

from kerbiq.config import SimParams
from kerbiq.engine.engine import Simulation
from kerbiq.engine.kpis import compute_kpis
from kerbiq.policies.baseline import P0Baseline
from tests.engine_fixture import make_graph, make_state, make_vehicles


def test_calibrated_params_file_validates() -> None:
    """If config/params.calibrated.yaml exists, it must validate cleanly via SimParams."""
    root = Path(__file__).resolve().parents[3]
    cal_path = root / "config/params.calibrated.yaml"
    if not cal_path.exists():
        cal_path = root / "config/params.yaml"
    params = SimParams.load(cal_path)
    assert params.choice.walk_time_coeff < 0
    assert params.choice.double_park_coeff < 0
    assert 60.0 <= params.choice.patience_s <= 600.0


def test_calibrated_outputs_pinned_within_tolerance() -> None:
    """Pin key outputs on the synthetic fixture under calibrated choice parameters."""
    root = Path(__file__).resolve().parents[3]
    cal_path = root / "config/params.calibrated.yaml"
    params = SimParams.load(cal_path if cal_path.exists() else root / "config/params.yaml")
    params = params.model_copy(
        update={"engine": params.engine.model_copy(update={"sim_start_s": 0, "sim_end_s": 3600})}
    )

    G = make_graph()
    state = make_state(G, seed=1)
    for v in make_vehicles(8):
        state.vehicles[v.id] = v
    sim = Simulation(G, state, params, P0Baseline())
    sim.run()
    kpis = compute_kpis(state, params)

    # Pinned bounds: all 8 vehicles served, non-negative emissions & valid compliance in [0, 1]
    assert kpis["n_vehicles_served"] == 8
    assert 0.0 <= kpis["compliance_rate"] <= 1.0
    assert kpis["co2_kg"] >= 0.0
    assert kpis["corridor_speed_kmh"] > 0.0
