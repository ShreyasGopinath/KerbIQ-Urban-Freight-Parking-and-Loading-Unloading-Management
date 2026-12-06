"""Abstract policy interface. A policy decides pricing, admission, and rule
changes at runtime. The engine calls these hooks at well-defined points.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from kerbiq.config import SimParams
    from kerbiq.engine.state import SimState
    from kerbiq.engine.vehicle import Vehicle


@dataclass
class BayRule:
    """Policy-imposed rule for a single bay at one point in time."""
    allowed_classes: list[str]
    price_per_hour: float
    active: bool = True


class Policy(ABC):
    """Base class every policy must implement."""

    name: str = "unnamed"

    @abstractmethod
    def bay_rules(self, t: float) -> dict[str, BayRule]:
        """Return per-bay overrides active at time t. Empty dict means no change."""

    @abstractmethod
    def price(self, bay_id: str, t: float, state: "SimState") -> float:
        """Current price (INR/hour) for the bay."""

    @abstractmethod
    def admission(self, vehicle: "Vehicle", bay_id: str, t: float) -> bool:
        """True if the vehicle may occupy this bay now."""

    def on_tick(self, state: "SimState") -> None:
        """Called every STATE_REFRESH. Default: no-op."""
        return None

    def preprocess_vehicles(
        self,
        state: "SimState",
        params: "SimParams",
    ) -> None:
        """Optional pre-run hook to transform vehicles (e.g. off-peak shift, micro-hub)."""
        return None

    def on_arrive_dest(
        self,
        vehicle: "Vehicle",
        dest_x: float,
        dest_y: float,
        state: "SimState",
        params: "SimParams",
    ) -> str | None:
        """Optional hook at destination arrival. Return a bay_id to force-assign, else None."""
        return None

    def describe(self) -> list[str]:
        """Human-readable summary lines for scenario cards."""
        return []
