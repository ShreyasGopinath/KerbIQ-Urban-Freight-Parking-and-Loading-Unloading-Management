"""P3 Reservation: 15-minute slot booking, no-show handling, and overstay penalties."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from pydantic import BaseModel, Field

from kerbiq.policies.base import BayRule, Policy

if TYPE_CHECKING:
    from kerbiq.config import SimParams
    from kerbiq.engine.state import SimState
    from kerbiq.engine.vehicle import Vehicle


class ReservationParams(BaseModel):
    """Validated parameters for P3 Reservation."""

    slot_s: int = Field(default=900, ge=60, le=3600)
    adoption_rate: float = Field(default=0.5, ge=0.0, le=1.0)
    no_show_prob: float = Field(default=0.1, ge=0.0, le=1.0)
    overstay_penalty_inr: float = Field(default=100.0, ge=0.0)
    booking_fee_inr: float = Field(default=10.0, ge=0.0)


class P3Reservation(Policy):
    """Pre-allocates 15-minute bay slots by earliest deadline with walk-distance preference.

    - Adopting vehicles request slots covering ``[scheduled_s, scheduled_s + dwell_s]``.
    - A booked slot may no-show with ``no_show_prob`` (releasing the reservation).
    - If a reserved vehicle arrives and its slot is still free, it is assigned directly.
    - If the vehicle dwells beyond its reserved slot boundary, ``overstay_penalty_inr``
      is recorded on ``vehicle.overstay_penalty_inr``.
    - Unbooked vehicles (or when ``adoption_rate == 0``) fall back to the MNL choice model.
    """

    name = "reservation"

    def __init__(self, cfg: ReservationParams | None = None) -> None:
        self.cfg = cfg or ReservationParams()
        # (bay_id, slot_idx) -> reserved vehicle_id
        self._slot_owner: dict[tuple[str, int], int] = {}
        # vehicle_id -> (bay_id, start_slot, end_slot)
        self._bookings: dict[int, tuple[str, int, int]] = {}

    def _slot_idx(self, t: float) -> int:
        return int(t // self.cfg.slot_s)

    def preprocess_vehicles(self, state: "SimState", params: "SimParams") -> None:
        self._slot_owner.clear()
        self._bookings.clear()
        if self.cfg.adoption_rate <= 0.0:
            return

        r2 = params.choice.walk_radius_m ** 2
        # Earliest-deadline-first order (by scheduled_s + dwell_s)
        ordered = sorted(
            state.vehicles.values(),
            key=lambda v: (v.scheduled_s + v.dwell_s, v.scheduled_s, v.id),
        )

        # Quick lookup of dest coords via dest_edge bays or node average
        bay_by_edge: dict[tuple[int, int, int], tuple[float, float]] = {}
        for bid, ek, bx, by in state.bay_coords:
            bay_by_edge.setdefault(ek, (bx, by))

        for v in ordered:
            if state.rng.random() >= self.cfg.adoption_rate:
                continue
            if state.rng.random() < self.cfg.no_show_prob:
                # No-show: slot is never claimed on arrival
                continue

            dx0, dy0 = bay_by_edge.get(v.dest_edge, (0.0, 0.0))
            s0 = self._slot_idx(v.scheduled_s)
            s1 = self._slot_idx(v.scheduled_s + v.dwell_s)

            # Candidate legal bays within walk radius, sorted by walking distance
            cands: list[tuple[float, str]] = []
            for bid, _ek, bx, by in state.bay_coords:
                bay = state.bays[bid]
                if bay.legal_flag != 1 or v.cls not in bay.allowed_classes:
                    continue
                if bay.capacity_by_class.get(v.cls, 0) <= 0:
                    continue
                dist2 = (bx - dx0) ** 2 + (by - dy0) ** 2
                if bay_by_edge.get(v.dest_edge) is not None and dist2 > r2:
                    continue
                cands.append((math.sqrt(dist2), bid))
            cands.sort(key=lambda item: (item[0], item[1]))

            for _dist, bid in cands:
                slots = range(s0, s1 + 1)
                if all((bid, s) not in self._slot_owner for s in slots):
                    for s in slots:
                        self._slot_owner[(bid, s)] = v.id
                    self._bookings[v.id] = (bid, s0, s1)
                    v.reserved_bay_id = bid
                    break

    def on_arrive_dest(
        self,
        vehicle: "Vehicle",
        dest_x: float,  # noqa: ARG002
        dest_y: float,  # noqa: ARG002
        state: "SimState",
        params: "SimParams",  # noqa: ARG002
    ) -> str | None:
        booking = self._bookings.get(vehicle.id)
        if booking is None:
            return None
        bid, _s0, s1 = booking
        bay = state.bays.get(bid)
        if bay is None or bay.legal_flag != 1:
            return None
        cap = bay.capacity_by_class.get(vehicle.cls, 0)
        if len(bay.occupants) >= cap:
            return None
        # Check overstay relative to booked slot end
        booked_end_s = float((s1 + 1) * self.cfg.slot_s)
        if state.t_now + vehicle.dwell_s > booked_end_s:
            vehicle.overstay_penalty_inr += self.cfg.overstay_penalty_inr
        return bid

    def bay_rules(self, t: float) -> dict[str, BayRule]:  # noqa: ARG002
        return {}

    def price(self, bay_id: str, t: float, state: "SimState") -> float:  # noqa: ARG002
        base = state.bays[bay_id].price_per_hour if bay_id in state.bays else 0.0
        return base + self.cfg.booking_fee_inr

    def admission(self, vehicle: "Vehicle", bay_id: str, t: float) -> bool:
        s = self._slot_idx(t)
        owner = self._slot_owner.get((bay_id, s))
        if owner is not None and owner != vehicle.id:
            return False
        return True

    def describe(self) -> list[str]:
        return [
            f"P3 Reservation: slot={self.cfg.slot_s}s, adoption={self.cfg.adoption_rate:.0%}, "
            f"no_show={self.cfg.no_show_prob:.0%}, "
            f"overstay_penalty={self.cfg.overstay_penalty_inr:.0f} INR"
        ]
