"""KPI and timeseries schema tests.

Verifies that compute_kpis returns all required fields and that
build_timeseries produces the correct column set after a full engine run.
"""

from __future__ import annotations

from kerbiq.engine.engine import Simulation
from kerbiq.engine.kpis import build_timeseries, compute_kpis
from kerbiq.policies.baseline import P0Baseline
from tests.engine_fixture import make_graph, make_params, make_state, make_vehicles

_REQUIRED_TIMESERIES_COLS = {
    "bin_start_s",
    "arrivals",
    "park_starts",
    "dp_count_mean",
    "bay_util_mean",
    "corridor_speed_kmh",
}

_REQUIRED_KPI_KEYS = {
    "n_vehicles_scheduled",
    "n_vehicles_served",
    "mean_delay_s",
    "mean_search_s",
    "median_search_s",
    "dp_minutes_total",
    "compliance_rate",
    "mean_utilisation",
    "utilisation_by_hour",
    "corridor_speed_kmh",
    "corridor_speed_by_hour",
    "dp_minutes_by_edge",
    "co2_kg",
    "veh_hours_lost",
    "revenue_inr",
    "fines_inr",
    "equity_gini_dwell",
}


def _run_fixture(seed: int = 1, n_vehicles: int = 5) -> tuple:
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=seed)
    for v in make_vehicles(n_vehicles):
        state.vehicles[v.id] = v
    sim = Simulation(G, state, params, P0Baseline())
    sim.run()
    return state, params


def test_timeseries_has_required_columns() -> None:
    state, params = _run_fixture()
    ts = build_timeseries(state, params)
    missing = _REQUIRED_TIMESERIES_COLS - set(ts.columns)
    assert not missing, f"Timeseries missing columns: {missing}"


def test_timeseries_bin_count_matches_window() -> None:
    state, params = _run_fixture()
    ts = build_timeseries(state, params)
    window_s = params.engine.sim_end_s - params.engine.sim_start_s
    expected_bins = window_s // params.engine.timeseries_bin_s
    assert len(ts) == expected_bins


def test_dp_count_mean_non_negative() -> None:
    state, params = _run_fixture()
    ts = build_timeseries(state, params)
    assert (ts["dp_count_mean"] >= 0).all()


def test_bay_util_mean_bounded() -> None:
    state, params = _run_fixture()
    ts = build_timeseries(state, params)
    assert (ts["bay_util_mean"] >= 0).all()
    assert (ts["bay_util_mean"] <= 1.0 + 1e-9).all()


def test_corridor_speed_non_negative() -> None:
    state, params = _run_fixture()
    ts = build_timeseries(state, params)
    assert (ts["corridor_speed_kmh"] >= 0).all()


def test_kpis_has_all_required_keys() -> None:
    state, params = _run_fixture()
    kpis = compute_kpis(state, params)
    missing = _REQUIRED_KPI_KEYS - set(kpis.keys())
    assert not missing, f"KPIs missing keys: {missing}"


def test_utilisation_by_hour_is_dict_of_fractions() -> None:
    state, params = _run_fixture()
    kpis = compute_kpis(state, params)
    ubh = kpis["utilisation_by_hour"]
    assert isinstance(ubh, dict)
    for h, val in ubh.items():
        assert isinstance(h, int)
        assert 0.0 <= val <= 1.0 + 1e-9, f"utilisation_by_hour[{h}] = {val} out of [0,1]"


def test_corridor_speed_by_hour_is_dict() -> None:
    state, params = _run_fixture()
    kpis = compute_kpis(state, params)
    csbh = kpis["corridor_speed_by_hour"]
    assert isinstance(csbh, dict)
    for val in csbh.values():
        assert val >= 0.0


def test_dp_minutes_by_edge_non_negative() -> None:
    # Force double-parking so the dict is non-empty
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=42)
    for bay in state.bays.values():
        bay.capacity_by_class = {k: 0 for k in bay.capacity_by_class}
    for v in make_vehicles(5):
        state.vehicles[v.id] = v
    sim = Simulation(G, state, params, P0Baseline())
    sim.run()
    kpis = compute_kpis(state, params)
    for val in kpis["dp_minutes_by_edge"].values():
        assert val >= 0.0


def test_mean_search_s_non_negative() -> None:
    state, params = _run_fixture()
    kpis = compute_kpis(state, params)
    assert kpis["mean_search_s"] >= 0.0


def test_timeseries_empty_state() -> None:
    """build_timeseries handles an empty event log gracefully."""
    G = make_graph()
    params = make_params()
    state = make_state(G, seed=1)  # no vehicles
    ts = build_timeseries(state, params)
    assert set(ts.columns) >= _REQUIRED_TIMESERIES_COLS


# ── Regression (2026-12-01): KPIs use realised, not planned, parked time ────


def _vehicle(state_val, option, park_start, park_end, dwell):  # type: ignore[no-untyped-def]
    from kerbiq.engine.vehicle import Vehicle

    v = Vehicle(id=1, cls="lcv", origin_edge=(1, 2, 0), dest_edge=(1, 2, 0),
                dest_offset_m=50.0, scheduled_s=10.0, dwell_s=dwell, poi_id="p")
    v.state = state_val
    v.chosen_option = option
    v.park_start_s = park_start
    v.park_end_s = park_end
    return v


def test_parked_interval_uses_forced_departure() -> None:
    from kerbiq.engine.kpis import parked_interval
    from kerbiq.engine.vehicle import VehicleState

    v = _vehicle(VehicleState.DEPARTED, "double", 100.0, 160.0, dwell=600.0)
    assert parked_interval(v, 3600.0) == (100.0, 160.0)


def test_parked_interval_clips_vehicles_still_parked_at_close() -> None:
    from kerbiq.engine.kpis import parked_interval
    from kerbiq.engine.vehicle import VehicleState

    v = _vehicle(VehicleState.PARKED_DOUBLE, "double", 3500.0, 0.0, dwell=600.0)
    assert parked_interval(v, 3600.0) == (3500.0, 3600.0)


def test_dp_minutes_count_realised_time_after_fine() -> None:
    """A fined, force-departed double-parker contributes its actual minutes only."""
    from kerbiq.engine.vehicle import VehicleState

    G = make_graph()
    params = make_params()
    state = make_state(G, seed=1)
    v = _vehicle(VehicleState.DEPARTED, "double", 100.0, 160.0, dwell=600.0)
    state.vehicles[v.id] = v
    k = compute_kpis(state, params)
    assert abs(k["dp_minutes_total"] - 1.0) < 1e-9  # 60 s, not the planned 600 s


def test_n_vehicles_in_window_excludes_out_of_window_demand() -> None:
    G = make_graph()
    params = make_params()  # window 0-3600 s
    state = make_state(G, seed=1)
    for v in make_vehicles(3):
        state.vehicles[v.id] = v
    late = make_vehicles(4)[3]
    late.id = 99
    late.scheduled_s = 5000.0
    state.vehicles[late.id] = late
    k = compute_kpis(state, params)
    assert k["n_vehicles_scheduled"] == 4
    assert k["n_vehicles_in_window"] == 3
