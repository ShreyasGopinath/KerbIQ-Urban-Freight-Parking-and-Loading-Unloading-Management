"""Per-bin economic quantities for replay counters (output only).

Spreads each completed ("served") vehicle's contribution over the time it
was incurred, so that summing the bins reproduces the day KPIs exactly:

- ``veh_hours_lost``: the vehicle's delay (en-route time minus distance at the
  delay reference speed, as in ``compute_kpis``), spread uniformly over its
  trip [depart, arrive].
- ``co2_kg``: travel CO2 spread over the trip; idling CO2 spread over the time
  it was actually parked (``parked_interval``).
- ``fines_inr``: each fine at the enforcement tick when it was issued.

Only served vehicles count, matching ``compute_kpis``.
"""

from __future__ import annotations

from typing import Any

import numpy as np

from kerbiq.config import SimParams
from kerbiq.engine.events import EventType
from kerbiq.engine.state import SimState
from kerbiq.engine.vehicle import VehicleState


def _spread(out: np.ndarray, amount: float, a: float, b: float, t0: float, bin_s: float) -> None:
    """Add `amount` to bins in proportion to their overlap with [a, b] (point mass if a == b)."""
    n = len(out)
    if amount == 0.0:
        return
    if b <= a:
        out[min(n - 1, max(0, int((a - t0) // bin_s)))] += amount
        return
    lo = max(0, int((a - t0) // bin_s))
    hi = min(n - 1, int((b - t0) // bin_s))
    for k in range(lo, hi + 1):
        s = t0 + k * bin_s
        ov = min(b, s + bin_s) - max(a, s)
        if ov > 0:
            out[k] += amount * ov / (b - a)


def economic_bins(state: SimState, params: SimParams, n_bins: int) -> dict[str, list[float]]:
    from kerbiq.engine.kpis import parked_interval  # local import: kpis imports this module

    t0 = float(params.engine.sim_start_s)
    t1 = float(params.engine.sim_end_s)
    bin_s = float(params.engine.timeseries_bin_s)
    ref_m_s = params.congestion.delay_reference_speed_kmh * 1000.0 / 3600.0
    vhl = np.zeros(n_bins)
    co2 = np.zeros(n_bins)
    fines = np.zeros(n_bins)
    served: set[int] = set()
    for v in state.vehicles.values():
        if v.state != VehicleState.DEPARTED:
            continue
        served.add(v.id)
        en_route = max(v.arrive_dest_s - v.depart_s, 0.0)
        delay_s = max(en_route - v.distance_m / ref_m_s, 0.0)
        _spread(vhl, delay_s / 3600.0, v.depart_s, v.arrive_dest_s, t0, bin_s)
        g_km = params.emissions.co2_g_per_km.get(v.cls, 0.0)
        g_idle = params.emissions.idling_co2_g_per_min.get(v.cls, 0.0)
        _spread(co2, v.distance_m / 1000.0 * g_km / 1000.0, v.depart_s, v.arrive_dest_s, t0, bin_s)
        a, b = parked_interval(v, t1)
        _spread(co2, v.idle_s / 60.0 * g_idle / 1000.0, a, b, t0, bin_s)
    for row in state.event_log:
        if int(row.get("event", -1)) != int(EventType.ENFORCEMENT_TICK):
            continue
        fine: Any = row.get("fine")
        if fine is None or int(row.get("vehicle_id", -1)) not in served:
            continue
        _spread(fines, float(fine), float(row["t"]), float(row["t"]), t0, bin_s)
    return {"veh_hours_lost": vhl.tolist(), "co2_kg": co2.tolist(), "fines_inr": fines.tolist()}


__all__ = ["economic_bins"]
