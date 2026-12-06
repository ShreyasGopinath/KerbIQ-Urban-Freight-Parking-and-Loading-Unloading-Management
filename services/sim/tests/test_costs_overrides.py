"""Programme costs, bay overrides and price-at-start revenue (2026-12-03)."""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from kerbiq.config import EconomicsParams, SimParams
from kerbiq.engine.costs import programme_cost
from kerbiq.engine.scenario import BayOverride, PolicySpec, Scenario, apply_bay_overrides
from kerbiq.optimise.runner import load_assets, run_in_memory
from tests.engine_fixture import make_graph, make_state

ROOT = Path(__file__).resolve().parents[3]


def test_programme_cost_components() -> None:
    econ = EconomicsParams()
    base = programme_cost(Scenario(name="b"), econ)
    assert base == {"enforcement": 2000.0, "total": 2000.0}
    sc = Scenario(
        name="x",
        policies=[
            PolicySpec(type="static_zones", params={"n_bays": 10}),
            PolicySpec(type="reservation", params={"adoption_rate": 0.5}),
            PolicySpec(type="micro_hub", params={"consolidation_share": 0.25}),
        ],
    )
    c = programme_cost(sc, econ)
    assert c["static_zones"] == 2000.0 and c["reservation"] == 1000.0 and c["micro_hub"] == 2000.0
    assert c["total"] == pytest.approx(2000 + 1000 + 2000 + 2000)


def test_unknown_bay_override_is_rejected() -> None:
    state = make_state(make_graph())
    with pytest.raises(ValueError, match="unknown bay_id"):
        apply_bay_overrides(state.bays, [BayOverride(bay_id="nope", legal_flag=0)])
    apply_bay_overrides(state.bays, [BayOverride(bay_id="b1", legal_flag=0, price_per_hour=5.0)])
    assert state.bays["b1"].legal_flag == 0 and state.bays["b1"].price_per_hour == 5.0
    assert state.bays["b1"].allowed_classes == ["lcv", "goods3w"]  # untouched field kept


def test_converting_busiest_bay_to_no_stopping_moves_its_users() -> None:
    params = SimParams.load(ROOT / "config/params.calibrated.yaml")
    assets = load_assets(ROOT)
    base = Scenario.load(ROOT / "scenarios/baseline.yaml")
    _, st = run_in_memory(assets, base, params, 1)
    ev = pd.DataFrame(st.event_log)
    used = ev[(ev.event == 4) & (ev["mode"] == "legal")].bay_id.value_counts()
    busiest = str(used.index[0])
    conv = base.model_copy(update={"bay_overrides": [BayOverride(bay_id=busiest, legal_flag=0)]})
    _, st2 = run_in_memory(assets, conv, params, 1)
    ev2 = pd.DataFrame(st2.event_log)
    assert ((ev2.event == 4) & (ev2.bay_id == busiest)).sum() == 0
    # Unchanged scenario without overrides reproduces the same events (no side effects).
    _, st3 = run_in_memory(assets, base, params, 1)
    assert st3.event_log == st.event_log


def test_revenue_uses_price_in_force_at_stop_start() -> None:
    params = SimParams.load(ROOT / "config/params.calibrated.yaml")
    assets = load_assets(ROOT)
    sc = Scenario.load(ROOT / "scenarios/static_zones.yaml").model_copy(deep=True)
    for p in sc.policies:
        if p.type == "static_zones":
            p.params["price_per_hour"] = 30.0
    kpis, st = run_in_memory(assets, sc, params, 1)
    ev = pd.DataFrame(st.event_log)
    starts = ev[(ev.event == 4) & (ev["mode"] == "legal")]
    assert set(starts["price"].dropna().unique()) <= {0.0, 30.0}
    assert kpis["revenue_inr"] >= 0.0
    paid = sum(v.price_paid_per_hr for v in st.vehicles.values() if v.chosen_option == "legal")
    assert (paid > 0) == (kpis["revenue_inr"] > 0)
