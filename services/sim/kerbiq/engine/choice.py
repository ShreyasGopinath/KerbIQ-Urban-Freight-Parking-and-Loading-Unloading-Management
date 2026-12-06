"""Multinomial logit parking choice at destination.

Alternatives, in this order:
    1..N  legal bay candidates (up to walk_radius_m away)
    N+1   wait/cruise (retry search after a short loop)
    N+2   double-park (on the destination edge)
    N+3   footpath park
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Callable

import numpy as np

from kerbiq.config import ChoiceParams, EnforcementParams
from kerbiq.engine.state import BayState, SimState
from kerbiq.engine.vehicle import Vehicle

AdmitFn = Callable[[Vehicle, str, float], bool]
PriceFn = Callable[[str, float, SimState], float]


@dataclass
class Alternative:
    kind: str                       # "legal" | "cruise" | "double" | "footpath"
    utility: float
    bay: BayState | None = None




def _bay_utility(
    bay: BayState,
    dx: float, dy: float,
    cls: str,
    price: float,
    cp: ChoiceParams,
) -> float:
    dist_m = math.hypot(dx, dy)
    walk_s = dist_m / cp.walk_speed_m_s
    cap = max(bay.capacity_by_class.get(cls, 1), 1)
    occ_frac = len(bay.occupants) / cap
    return (
        cp.walk_time_coeff * walk_s
        + cp.price_coeff * price
        + cp.occupancy_coeff * occ_frac
    )


def _candidate_bays(
    vehicle: Vehicle, dest_x: float, dest_y: float,
    state: SimState, cp: ChoiceParams,
    policy_admits: AdmitFn, policy_price: PriceFn,
) -> list[Alternative]:
    """Return available legal bay alternatives within walk radius."""
    out: list[Alternative] = []
    r2 = cp.walk_radius_m ** 2
    for bay_id, _ek, bx, by in state.bay_coords:
        dx = bx - dest_x
        dy = by - dest_y
        if dx * dx + dy * dy > r2:
            continue
        bay = state.bays[bay_id]
        if bay.legal_flag != 1:
            continue
        if vehicle.cls not in bay.allowed_classes:
            continue
        cap = bay.capacity_by_class.get(vehicle.cls, 0)
        if len(bay.occupants) >= cap:
            continue
        if not policy_admits(vehicle, bay_id, state.t_now):
            continue
        price = policy_price(bay_id, state.t_now, state)
        u = _bay_utility(bay, dx, dy, vehicle.cls, price, cp)
        out.append(Alternative(kind="legal", utility=u, bay=bay))
    return out


def choose(
    vehicle: Vehicle,
    dest_x: float, dest_y: float,
    state: SimState,
    cp: ChoiceParams,
    enf: EnforcementParams,
    dp_blockage_factor: float,
    policy_admits: AdmitFn,
    policy_price: PriceFn,
) -> tuple[Alternative, np.ndarray]:
    """Sample one parking action for the vehicle. Returns (alt, probs).

    Choice set: {best legal bay, cruise, double-park, footpath}. Legal bays
    enter as ONE alternative, the highest-utility available bay (nested logit
    with a perfectly correlated legal nest). Entering every 6 m bay segment
    separately (plain MNL) made P(legal) grow with the number of segments
    in walking range, an IIA artefact rather than behaviour.
    """
    bays = _candidate_bays(vehicle, dest_x, dest_y, state, cp, policy_admits, policy_price)
    # max() keeps the first of equal utilities: deterministic in bay_coords order.
    alts = [max(bays, key=lambda a: a.utility)] if bays else []

    # Cruise alternative — disutility grows with retries so eventually fallback dominates
    expected_wait_s = cp.cruise_wait_step_s * (vehicle.search_retries + 1)
    alts.append(Alternative(kind="cruise", utility=cp.wait_coeff * expected_wait_s))

    # Double-park alternative — incorporates expected fine cost in money units
    dwell_min = max(vehicle.dwell_s / 60.0, 0.1)
    expected_fine_inr = enf.fine_probability_per_min * dwell_min * enf.fine_amount_inr
    double_u = cp.double_park_coeff + cp.price_coeff * expected_fine_inr
    alts.append(Alternative(kind="double", utility=double_u))

    # Footpath — fixed disutility
    alts.append(Alternative(kind="footpath", utility=cp.footpath_park_coeff))

    # Softmax
    u = np.array([a.utility for a in alts], dtype=float)
    u -= u.max()  # numeric stability
    w = np.exp(u)
    probs = w / w.sum()

    idx = int(state.rng.choice(len(alts), p=probs))
    return alts[idx], probs
