"""Per-bin economic columns must sum exactly to the day KPIs (conservation)."""

from __future__ import annotations

from pathlib import Path

import pytest

from kerbiq.config import SimParams
from kerbiq.engine.kpis import build_timeseries, compute_kpis
from kerbiq.engine.scenario import Scenario
from kerbiq.optimise.runner import load_assets, run_in_memory

ROOT = Path(__file__).resolve().parents[3]


@pytest.mark.parametrize("scenario", ["baseline", "combined_example"])
def test_economic_bins_sum_to_day_kpis(scenario: str) -> None:
    params = SimParams.load(ROOT / "config/params.calibrated.yaml")
    assets = load_assets(ROOT)
    sc = Scenario.load(ROOT / f"scenarios/{scenario}.yaml")
    kpis, state = run_in_memory(assets, sc, params, 1)
    eff = params  # run_in_memory applies scenario overrides internally; KPIs use the same window
    ts = build_timeseries(state, eff)
    assert ts["veh_hours_lost"].sum() == pytest.approx(kpis["veh_hours_lost"], rel=1e-9, abs=1e-9)
    assert ts["co2_kg"].sum() == pytest.approx(kpis["co2_kg"], rel=1e-9)
    assert ts["fines_inr"].sum() == pytest.approx(kpis["fines_inr"], abs=1e-6)
    assert (ts[["veh_hours_lost", "co2_kg", "fines_inr"]] >= 0).all().all()
    assert compute_kpis(state, eff)["co2_kg"] == pytest.approx(kpis["co2_kg"])
