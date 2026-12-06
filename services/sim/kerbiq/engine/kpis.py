"""KPI aggregation from completed simulation state.

Numbers shown here are derived from simulation output — never from assumed
real-world statistics. Any missing vehicle is counted as `not_served`.
"""

from __future__ import annotations

from typing import Any

import numpy as np
import pandas as pd

from kerbiq.config import SimParams
from kerbiq.engine.kpi_bins import economic_bins
from kerbiq.engine.state import SimState, bay_capacity
from kerbiq.engine.vehicle import VehicleState


def _gini(values: np.ndarray) -> float:
    if len(values) == 0:
        return 0.0
    v = np.sort(np.abs(values))
    n = len(v)
    s = v.sum()
    if s <= 0:
        return 0.0
    cum = np.cumsum(v)
    return float((n + 1 - 2 * cum.sum() / s) / n)


def parked_interval(v: Any, sim_end_s: float) -> tuple[float, float]:
    """(start, end) of the time a vehicle actually occupied the kerb or lane.

    Uses the realised end (PARK_END, which may come early when a fine forces
    departure); a vehicle still parked when the simulation stops is clipped at
    sim_end_s. Planned dwell (``dwell_s``) is NOT the occupancy duration.
    """
    start = float(v.park_start_s)
    if v.state == VehicleState.DEPARTED:
        return start, max(float(v.park_end_s), start)
    return start, max(min(start + float(v.dwell_s), float(sim_end_s)), start)


def compute_kpis(state: SimState, params: SimParams) -> dict[str, Any]:
    vs = list(state.vehicles.values())
    n = len(vs)
    served = [v for v in vs if v.state == VehicleState.DEPARTED]
    n_served = len(served)

    def arr(attr: str) -> np.ndarray:
        return np.array([getattr(v, attr) for v in served], dtype=float) if served else np.array([])

    # Expected free-flow travel time per vehicle = distance / reference speed.
    # Delay = realised en-route time - free-flow time, clamped at 0.
    en_route_s = np.array([
        max(v.arrive_dest_s - v.depart_s, 0.0) for v in served
    ]) if served else np.array([])
    dist = arr("distance_m")
    # Free-flow baseline: distance / corridor reference speed (congestion.delay_reference_speed_kmh)
    ref_speed_m_s = params.congestion.delay_reference_speed_kmh * 1000.0 / 3600.0
    ff_time = dist / ref_speed_m_s if len(dist) else np.array([])
    delay = np.maximum(en_route_s - ff_time, 0.0)

    # Search time per vehicle
    search_s = np.array([
        max(v.park_start_s - v.arrive_dest_s, 0.0) for v in served
    ]) if served else np.array([])

    sim_end = float(params.engine.sim_end_s)

    def occupied_s(v: Any) -> float:
        a, b = parked_interval(v, sim_end)
        return b - a

    # Double-park minutes total (realised, not planned, dwell)
    dp_minutes = 0.0
    for v in served:
        if v.chosen_option == "double":
            dp_minutes += occupied_s(v) / 60.0

    # Compliance = legal / served
    legal_count = sum(1 for v in served if v.chosen_option == "legal")
    compliance_rate = (legal_count / n_served) if n_served else 0.0

    # Utilisation totals
    # Legal loading capacity only: no-stopping kerb is not supply.
    total_cap = sum(bay_capacity(b) for b in state.bays.values() if b.legal_flag == 1)
    util_total = sum(b.occupied_veh_seconds for b in state.bays.values())
    sim_seconds = max(params.engine.sim_end_s - params.engine.sim_start_s, 1)
    mean_util = util_total / (sim_seconds * max(total_cap, 1))

    # Corridor speed from distance / en_route_s
    total_dist_m = dist.sum() if len(dist) else 0.0
    total_time_s = en_route_s.sum() if len(en_route_s) else 0.0
    corridor_speed_kmh = (
        (total_dist_m / total_time_s) * 3.6 if total_time_s > 0 else 0.0
    )

    # Emissions
    co2_g = 0.0
    for v in served:
        g_km = params.emissions.co2_g_per_km.get(v.cls, 0.0)
        g_idle = params.emissions.idling_co2_g_per_min.get(v.cls, 0.0)
        co2_g += v.distance_m / 1000.0 * g_km
        co2_g += v.idle_s / 60.0 * g_idle
    co2_kg = co2_g / 1000.0

    # Vehicle-hours lost = sum(delay_s) / 3600
    veh_hours_lost = float(delay.sum() / 3600.0) if len(delay) else 0.0

    # Revenue = price in force at the start of each legal stop x hours occupied.
    # (Previously used the bay's end-of-day price, wrong under dynamic pricing.)
    revenue_inr = 0.0
    for v in served:
        if v.chosen_option == "legal" and v.chosen_bay_id is not None:
            revenue_inr += v.price_paid_per_hr * (occupied_s(v) / 3600.0)

    fines_inr = float(sum(v.fine_inr for v in served))
    overstay_penalties_inr = float(sum(v.overstay_penalty_inr for v in served))
    hub_cost_inr = float(sum(v.hub_cost_inr for v in served))

    # Equity Gini of dwell time across vehicle classes
    dwells = np.array([v.dwell_s for v in served]) if served else np.array([])
    equity_gini = _gini(dwells)

    # ── Hourly breakdowns ─────────────────────────────────────────────────────
    sim_start_h = int(params.engine.sim_start_s // 3600)
    sim_end_h = int(params.engine.sim_end_s // 3600)

    # utilisation_by_hour: fraction of bay capacity occupied each hour.
    # Computed by distributing each legal-park interval across calendar hours.
    hour_occ: dict[int, float] = {}
    for v in served:
        if v.chosen_option != "legal":
            continue
        ps, pe = parked_interval(v, sim_end)
        h0, h1 = int(ps // 3600), int(pe // 3600)
        for h in range(h0, h1 + 1):
            h_lo, h_hi = float(h * 3600), float((h + 1) * 3600)
            overlap = min(pe, h_hi) - max(ps, h_lo)
            if overlap > 0:
                hour_occ[h] = hour_occ.get(h, 0.0) + overlap
    utilisation_by_hour: dict[int, float] = {
        h: hour_occ.get(h, 0.0) / max(3600.0 * total_cap, 1.0)
        for h in range(sim_start_h, sim_end_h)
    }

    # corridor_speed_by_hour: mean corridor speed (km/h) for vehicles that departed
    # within each calendar hour.
    hour_dist: dict[int, float] = {}
    hour_time: dict[int, float] = {}
    for v in served:
        h = int(v.depart_s // 3600)
        hour_dist[h] = hour_dist.get(h, 0.0) + v.distance_m
        hour_time[h] = hour_time.get(h, 0.0) + max(v.arrive_dest_s - v.depart_s, 0.0)
    corridor_speed_by_hour: dict[int, float] = {
        h: (hour_dist[h] / hour_time[h] * 3.6) if hour_time.get(h, 0.0) > 0 else 0.0
        for h in range(sim_start_h, sim_end_h)
    }

    # dp_minutes_by_edge: total double-park minutes contributed by each edge.
    # Edge key serialised as "u_v_k" for JSON compatibility.
    dp_minutes_by_edge: dict[str, float] = {}
    for v in served:
        if v.chosen_option != "double":
            continue
        ek = f"{v.dest_edge[0]}_{v.dest_edge[1]}_{v.dest_edge[2]}"
        dp_minutes_by_edge[ek] = dp_minutes_by_edge.get(ek, 0.0) + occupied_s(v) / 60.0

    return {
        "n_vehicles_scheduled": int(n),
        # Deliveries dispatched inside the simulated window (the fair denominator for "served").
        "n_vehicles_in_window": int(sum(
            1 for v in vs
            if params.engine.sim_start_s <= v.scheduled_s < params.engine.sim_end_s
        )),
        "n_vehicles_served": int(n_served),
        "mean_delay_s": float(delay.mean()) if len(delay) else 0.0,
        "mean_search_s": float(search_s.mean()) if len(search_s) else 0.0,
        "median_search_s": float(np.median(search_s)) if len(search_s) else 0.0,
        "dp_minutes_total": float(dp_minutes),
        "compliance_rate": float(compliance_rate),
        "mean_utilisation": float(mean_util),
        "utilisation_by_hour": utilisation_by_hour,
        "corridor_speed_kmh": float(corridor_speed_kmh),
        "corridor_speed_by_hour": corridor_speed_by_hour,
        "dp_minutes_by_edge": dp_minutes_by_edge,
        "co2_kg": float(co2_kg),
        "veh_hours_lost": float(veh_hours_lost),
        "revenue_inr": float(revenue_inr),
        "fines_inr": float(fines_inr),
        "overstay_penalties_inr": float(overstay_penalties_inr),
        "hub_cost_inr": float(hub_cost_inr),
        "equity_gini_dwell": float(equity_gini),
    }


def build_timeseries(state: SimState, params: SimParams) -> pd.DataFrame:
    """5-minute bins with arrivals, park starts, DP count, bay utilisation, speed.

    All columns are derived from the event log and vehicle records — no
    hardcoded values.
    """
    bin_s = params.engine.timeseries_bin_s
    t0 = params.engine.sim_start_s
    t1 = params.engine.sim_end_s
    bins = np.arange(t0, t1 + bin_s, bin_s, dtype=float)
    n_bins = len(bins) - 1

    # ── Arrivals and park-starts from event log ───────────────────────────────
    df = pd.DataFrame(state.event_log)
    if df.empty:
        return pd.DataFrame({
            "bin_start_s": bins[:-1],
            "arrivals": np.zeros(n_bins, dtype=int),
            "park_starts": np.zeros(n_bins, dtype=int),
            "dp_count_mean": np.zeros(n_bins),
            "bay_util_mean": np.zeros(n_bins),
            "corridor_speed_kmh": np.zeros(n_bins),
            "veh_hours_lost": np.zeros(n_bins),
            "co2_kg": np.zeros(n_bins),
            "fines_inr": np.zeros(n_bins),
        })

    df["bin"] = np.floor((df["t"] - t0) / bin_s).astype(int).clip(0, n_bins - 1)

    arrivals = df[df["event"] == 0].groupby("bin").size()       # VEHICLE_DEPART
    park_starts = df[df["event"] == 4].groupby("bin").size()    # PARK_START

    # ── Vehicle-level columns (dp count, bay util, speed) ────────────────────
    # Legal loading capacity only: no-stopping kerb is not supply.
    total_cap = sum(bay_capacity(b) for b in state.bays.values() if b.legal_flag == 1)

    dp_count_per_bin = np.zeros(n_bins, dtype=float)
    legal_occ_per_bin = np.zeros(n_bins, dtype=float)
    speed_dist = np.zeros(n_bins, dtype=float)
    speed_time = np.zeros(n_bins, dtype=float)

    for v in state.vehicles.values():
        # Corridor speed: attribute to the bin when the vehicle departed
        dep_bin = int((v.depart_s - t0) / bin_s)
        if 0 <= dep_bin < n_bins and v.state == VehicleState.DEPARTED:
            speed_dist[dep_bin] += v.distance_m
            speed_time[dep_bin] += max(v.arrive_dest_s - v.depart_s, 0.0)

        # Double-park: distribute presence across bins proportional to overlap
        if v.chosen_option == "double":
            ps, pe = parked_interval(v, t1)
            b_lo = max(0, int((ps - t0) / bin_s))
            b_hi = min(n_bins - 1, int((pe - t0) / bin_s))
            for b in range(b_lo, b_hi + 1):
                bin_lo = t0 + b * bin_s
                bin_hi = bin_lo + bin_s
                overlap = min(pe, bin_hi) - max(ps, bin_lo)
                if overlap > 0:
                    dp_count_per_bin[b] += overlap / bin_s

        # Legal bay: accumulate vehicle-seconds of occupancy per bin
        if v.chosen_option == "legal":
            ps, pe = parked_interval(v, t1)
            b_lo = max(0, int((ps - t0) / bin_s))
            b_hi = min(n_bins - 1, int((pe - t0) / bin_s))
            for b in range(b_lo, b_hi + 1):
                bin_lo = t0 + b * bin_s
                bin_hi = bin_lo + bin_s
                overlap = min(pe, bin_hi) - max(ps, bin_lo)
                if overlap > 0:
                    legal_occ_per_bin[b] += overlap

    corridor_speed_arr = np.divide(
        speed_dist,
        speed_time,
        out=np.zeros_like(speed_dist),
        where=speed_time > 0,
    ) * 3.6
    bay_util_arr = np.clip(legal_occ_per_bin / max(bin_s * total_cap, 1.0), 0.0, 1.0)

    out = pd.DataFrame({
        "bin_start_s": bins[:-1],
        "arrivals": [int(arrivals.get(i, 0)) for i in range(n_bins)],
        "park_starts": [int(park_starts.get(i, 0)) for i in range(n_bins)],
        "dp_count_mean": dp_count_per_bin.tolist(),
        "bay_util_mean": bay_util_arr.tolist(),
        "corridor_speed_kmh": corridor_speed_arr.tolist(),
        **economic_bins(state, params, n_bins),
    })
    return out
