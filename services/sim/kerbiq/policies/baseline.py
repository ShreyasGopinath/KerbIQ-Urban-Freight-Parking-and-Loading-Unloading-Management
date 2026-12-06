"""P0 baseline policy: free kerb, admission by class only, no rule changes."""

from __future__ import annotations

from typing import TYPE_CHECKING

from kerbiq.policies.base import BayRule, Policy

if TYPE_CHECKING:
    from kerbiq.engine.state import SimState
    from kerbiq.engine.vehicle import Vehicle


class P0Baseline(Policy):
    name = "baseline"

    def __init__(self, bays: dict[str, dict[str, object]] | None = None) -> None:
        # bays optional snapshot of inventory attributes; not needed at runtime
        self._bays = bays or {}

    def bay_rules(self, t: float) -> dict[str, BayRule]:  # noqa: ARG002
        return {}

    def price(self, bay_id: str, t: float, state: "SimState") -> float:  # noqa: ARG002
        return 0.0

    def admission(self, vehicle: "Vehicle", bay_id: str, t: float) -> bool:  # noqa: ARG002
        # The engine already checks `vehicle.cls in bay.allowed_classes`.
        # Baseline adds no further restriction.
        return True
