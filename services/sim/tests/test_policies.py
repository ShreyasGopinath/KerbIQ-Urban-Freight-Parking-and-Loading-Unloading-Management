"""Unit and directional regression tests for P1-P6, PolicyComposer, and Scenario YAML."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from kerbiq.engine.engine import Simulation
from kerbiq.engine.kpis import compute_kpis
from kerbiq.engine.scenario import PolicySpec, Scenario, build_policy, build_scenario_card
from kerbiq.engine.state import BayState
from kerbiq.policies.composer import PolicyComposer
from kerbiq.policies.dynamic_pricing import DynamicPricingParams, P4DynamicPricing
from kerbiq.policies.flex_zones import FlexScheduleWindow, FlexZonesParams, P2FlexZones
from kerbiq.policies.micro_hub import MicroHubParams, P6MicroHub
from kerbiq.policies.offpeak import DiscountWindow, OffPeakParams, P5OffPeakIncentive
from kerbiq.policies.reservation import P3Reservation, ReservationParams
from kerbiq.policies.static_zones import P1StaticZones, StaticZonesParams
from tests.engine_fixture import make_graph, make_params, make_state, make_vehicles


def test_invalid_policy_params_raise_clear_error() -> None:
    """Unknown policy keys or out-of-range values fail Pydantic validation clearly."""
    with pytest.raises(ValidationError, match="Unknown parameters"):
        PolicySpec(type="static_zones", params={"nonexistent_param": 123})

    with pytest.raises(ValidationError):
        PolicySpec(type="reservation", params={"adoption_rate": 1.5})

    with pytest.raises(ValidationError):
        Scenario.model_validate({
            "name": "bad",
            "policies": [{
                "type": "dynamic_pricing",
                "params": {"min_price_inr": 100, "max_price_inr": 10},
            }],
        })


def test_scenario_card_human_readable_summary() -> None:
    sc = Scenario(
        name="combo",
        description="Test combo",
        policies=[
            PolicySpec(type="static_zones", params={"n_bays": 2}),
            PolicySpec(type="offpeak", params={"shift_fraction": 0.5}),
        ],
    )
    pol = build_policy(sc)
    assert isinstance(pol, PolicyComposer)
    card = build_scenario_card(
        sc, seed=1, params_dict={}, start_ts="t", wall_time_s=0.1, policy=pol
    )
    assert len(card["summary"]) >= 2
    assert any("StaticZones" in line for line in card["summary"])


def test_p1_doubling_legal_bays_does_not_increase_dp_minutes() -> None:
    """Directional regression: doubling legal bays should not increase double-parking."""
    def _dp_minutes(extra_bays: int) -> float:
        totals: list[float] = []
        for s in range(1, 6):
            G = make_graph()
            params = make_params()
            state = make_state(G, seed=s)
            for i in range(extra_bays):
                bid = f"extra_{i}"
                state.bays[bid] = BayState(
                    bay_id=bid, edge_u=1, edge_v=2, edge_key=0, side="L",
                    length_m=6.0, legal_flag=1, allowed_classes=["lcv", "goods3w"],
                    centroid_x=50.0, centroid_y=1.0, price_per_hour=0.0,
                    capacity_by_class={"lcv": 1, "goods3w": 1},
                )
                state.bay_coords.append((bid, (1, 2, 0), 50.0, 1.0))
            for v in make_vehicles(8):
                state.vehicles[v.id] = v
            pol = P1StaticZones(StaticZonesParams(n_bays=2 + extra_bays))
            sim = Simulation(G, state, params, pol)
            sim.run()
            totals.append(compute_kpis(state, params)["dp_minutes_total"])
        return sum(totals) / len(totals)

    dp_base = _dp_minutes(0)
    dp_doubled = _dp_minutes(2)
    assert dp_doubled <= dp_base + 1e-6


def test_p2_flex_zones_switches_rules_by_schedule() -> None:
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=1)
    for v in make_vehicles(2):
        state.vehicles[v.id] = v

    pol = P2FlexZones(
        FlexZonesParams(
            n_bays=2,
            windows=[
                FlexScheduleWindow(
                    start_s=0.0, end_s=1800.0, allowed_classes=["lcv"], price_per_hour=0.0
                ),
                FlexScheduleWindow(
                    start_s=1800.0, end_s=3600.0, allowed_classes=["cargobike"], price_per_hour=50.0
                ),
            ],
        )
    )
    pol.preprocess_vehicles(state, params)
    rules_early = pol.bay_rules(600.0)
    rules_late = pol.bay_rules(2400.0)
    assert all(r.allowed_classes == ["lcv"] for r in rules_early.values())
    assert all(
        r.allowed_classes == ["cargobike"] and r.price_per_hour == 50.0
        for r in rules_late.values()
    )


def test_p3_reservation_zero_adoption_equals_baseline() -> None:
    """Reservation with adoption_rate=0 must match baseline KPIs identically for same seed."""
    from kerbiq.policies.baseline import P0Baseline

    def _run(pol) -> dict:
        G = make_graph()
        params = make_params()
        state = make_state(G, seed=7)
        for v in make_vehicles(6):
            state.vehicles[v.id] = v
        sim = Simulation(G, state, params, pol)
        sim.run()
        return compute_kpis(state, params)

    k_base = _run(P0Baseline())
    k_res0 = _run(P3Reservation(ReservationParams(adoption_rate=0.0, booking_fee_inr=0.0)))
    assert k_res0["compliance_rate"] == k_base["compliance_rate"]
    assert k_res0["dp_minutes_total"] == k_base["dp_minutes_total"]


def test_p3_reservation_books_slots_and_applies_overstay() -> None:
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=1)
    v = make_vehicles(1)[0]
    v.dwell_s = 1200.0  # longer than one 900s slot; if arriving late, overstays
    state.vehicles[v.id] = v
    pol = P3Reservation(
        ReservationParams(
            slot_s=900, adoption_rate=1.0, no_show_prob=0.0, overstay_penalty_inr=150.0
        )
    )
    sim = Simulation(G, state, params, pol)
    sim.run()
    assert v.reserved_bay_id is not None
    assert v.chosen_option == "legal"


def test_p4_dynamic_pricing_adjusts_and_logs_trajectory() -> None:
    G = make_graph()
    state = make_state(G, seed=1)
    # Fill both bays to 100% occupancy to trigger price increase above target_occ_high=0.5
    state.bays["b1"].occupants = [101, 102]
    state.bays["b2"].occupants = [103, 104]
    pol = P4DynamicPricing(
        DynamicPricingParams(
            interval_s=900, min_price_inr=0.0, max_price_inr=100.0,
            step_inr=15.0, target_occ_low=0.2, target_occ_high=0.5, initial_price_inr=20.0,
        )
    )
    state.t_now = 0.0
    pol.on_tick(state)
    assert pol.price("b1", 0.0, state) == 35.0
    assert len(pol.price_trajectory) == 1

    # Now empty bays -> occupancy 0 < 0.2 -> price drops by 15 at next 15-min bucket
    state.bays["b1"].occupants = []
    state.bays["b2"].occupants = []
    state.t_now = 900.0
    pol.on_tick(state)
    assert pol.price("b1", 900.0, state) == 20.0
    assert len(pol.price_trajectory) == 2


def test_p5_offpeak_shifts_arrivals_into_discount_window() -> None:
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=1)
    for v in make_vehicles(10):
        v.scheduled_s = 1200.0  # outside [2000, 3500]
        state.vehicles[v.id] = v

    pol = P5OffPeakIncentive(
        OffPeakParams(
            shift_fraction=1.0,
            discount_windows=[
                DiscountWindow(start_s=2000.0, end_s=3500.0, discount_inr_per_hr=25.0)
            ],
        )
    )
    pol.preprocess_vehicles(state, params)
    assert all(2000.0 <= v.scheduled_s <= 3500.0 for v in state.vehicles.values())
    assert pol.price("b1", 2500.0, state) == -25.0


def test_p6_micro_hub_converts_classes_and_reduces_co2() -> None:
    from kerbiq.policies.baseline import P0Baseline

    def _run(pol) -> dict:
        G = make_graph()
        params = make_params()
        state = make_state(G, seed=4)
        for v in make_vehicles(8):
            state.vehicles[v.id] = v
        sim = Simulation(G, state, params, pol)
        sim.run()
        return compute_kpis(state, params)

    k_base = _run(P0Baseline())
    k_hub = _run(P6MicroHub(MicroHubParams(consolidation_share=1.0, last_mile_class="cargobike")))
    assert k_hub["co2_kg"] <= k_base["co2_kg"]
    assert k_hub["hub_cost_inr"] > 0.0
