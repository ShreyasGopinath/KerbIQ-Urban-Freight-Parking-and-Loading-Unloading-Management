"""Composable policy wrapper combining multiple Policy instances."""

from __future__ import annotations

from typing import TYPE_CHECKING

from kerbiq.policies.base import BayRule, Policy

if TYPE_CHECKING:
    from kerbiq.config import SimParams
    from kerbiq.engine.state import SimState
    from kerbiq.engine.vehicle import Vehicle


class PolicyComposer(Policy):
    """Combines an ordered list of policies into a single Policy interface.

    Composition semantics:
    - ``bay_rules(t)``: later policies override earlier ones per ``bay_id``.
    - ``price(bay_id, t, state)``: starts from the bay's current price and lets
      each policy transform or override it in order.
    - ``admission(vehicle, bay_id, t)``: logical AND across all child policies.
    - ``on_tick(state)``: calls ``on_tick`` on each child, then syncs any active
      ``bay_rules`` onto ``state.bays``.
    """

    name = "composed"

    def __init__(self, policies: list[Policy]) -> None:
        self.policies = list(policies)

    def bay_rules(self, t: float) -> dict[str, BayRule]:
        merged: dict[str, BayRule] = {}
        for pol in self.policies:
            merged.update(pol.bay_rules(t))
        return merged

    def price(self, bay_id: str, t: float, state: "SimState") -> float:
        p = state.bays[bay_id].price_per_hour if bay_id in state.bays else 0.0
        for pol in self.policies:
            val = pol.price(bay_id, t, state)
            if val != 0.0 or pol.name in ("dynamic_pricing", "offpeak"):
                # Pricing policies return the effective price (or discounted price)
                if pol.name == "offpeak":
                    # OffPeakIncentive returns a negative offset during discount windows
                    p = p + val
                else:
                    p = val
        return p

    def admission(self, vehicle: "Vehicle", bay_id: str, t: float) -> bool:
        return all(pol.admission(vehicle, bay_id, t) for pol in self.policies)

    def on_tick(self, state: "SimState") -> None:
        for pol in self.policies:
            pol.on_tick(state)
        rules = self.bay_rules(state.t_now)
        for bay_id, rule in rules.items():
            bay = state.bays.get(bay_id)
            if bay is None:
                continue
            bay.allowed_classes = list(rule.allowed_classes)
            bay.price_per_hour = float(rule.price_per_hour)
            bay.legal_flag = 1 if rule.active else 0

    def preprocess_vehicles(self, state: "SimState", params: "SimParams") -> None:
        for pol in self.policies:
            pol.preprocess_vehicles(state, params)

    def on_arrive_dest(
        self,
        vehicle: "Vehicle",
        dest_x: float,
        dest_y: float,
        state: "SimState",
        params: "SimParams",
    ) -> str | None:
        for pol in self.policies:
            assigned = pol.on_arrive_dest(vehicle, dest_x, dest_y, state, params)
            if assigned is not None:
                return assigned
        return None

    def describe(self) -> list[str]:
        lines: list[str] = []
        for pol in self.policies:
            lines.extend(pol.describe())
        return lines
