"""P2 FlexZones: schedule-based rule switching per bay group."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, Field, model_validator

from kerbiq.policies.base import BayRule, Policy

if TYPE_CHECKING:
    from kerbiq.config import SimParams
    from kerbiq.engine.state import SimState
    from kerbiq.engine.vehicle import Vehicle


class FlexScheduleWindow(BaseModel):
    """A single time-of-day rule window for a flex-zone bay group."""

    start_s: float = Field(ge=0.0, lt=86400.0)
    end_s: float = Field(gt=0.0, le=86400.0)
    allowed_classes: list[str] = Field(
        default_factory=lambda: ["goods3w", "lcv", "mcv", "cargobike"]
    )
    price_per_hour: float = Field(default=0.0, ge=0.0)
    active: bool = True

    @model_validator(mode="after")
    def _check_order(self) -> "FlexScheduleWindow":
        if self.start_s >= self.end_s:
            raise ValueError("FlexScheduleWindow start_s must be < end_s")
        return self


class FlexZonesParams(BaseModel):
    """Validated parameters for P2 FlexZones."""

    n_bays: int = Field(default=20, ge=1, le=5000)
    windows: list[FlexScheduleWindow] = Field(
        default_factory=lambda: [
            FlexScheduleWindow(
                start_s=21600.0,
                end_s=39600.0,
                allowed_classes=["goods3w", "lcv", "mcv", "cargobike"],
                price_per_hour=0.0,
                active=True,
            ),
            FlexScheduleWindow(
                start_s=39600.0,
                end_s=64800.0,
                allowed_classes=["cargobike", "handcart"],
                price_per_hour=20.0,
                active=True,
            ),
        ]
    )


class P2FlexZones(Policy):
    """Applies time-of-day schedule windows to a managed group of bays."""

    name = "flex_zones"

    def __init__(self, cfg: FlexZonesParams | None = None) -> None:
        self.cfg = cfg or FlexZonesParams()
        self._group_bays: list[str] = []

    def preprocess_vehicles(self, state: "SimState", params: "SimParams") -> None:  # noqa: ARG002
        legal_bids = sorted(bid for bid, b in state.bays.items() if b.legal_flag == 1)
        all_bids = legal_bids or sorted(state.bays.keys())
        self._group_bays = all_bids[: min(self.cfg.n_bays, len(all_bids))]

    def _active_window(self, t: float) -> FlexScheduleWindow | None:
        for w in self.cfg.windows:
            if w.start_s <= t < w.end_s:
                return w
        return None

    def bay_rules(self, t: float) -> dict[str, BayRule]:
        w = self._active_window(t)
        if w is None:
            return {}
        rule = BayRule(
            allowed_classes=list(w.allowed_classes),
            price_per_hour=w.price_per_hour,
            active=w.active,
        )
        return {bid: rule for bid in self._group_bays}

    def price(self, bay_id: str, t: float, state: "SimState") -> float:
        if bay_id in self._group_bays:
            w = self._active_window(t)
            if w is not None:
                return w.price_per_hour
        return state.bays[bay_id].price_per_hour if bay_id in state.bays else 0.0

    def admission(self, vehicle: "Vehicle", bay_id: str, t: float) -> bool:
        if bay_id not in self._group_bays:
            return True
        w = self._active_window(t)
        if w is None:
            return True
        return w.active and (vehicle.cls in w.allowed_classes)

    def describe(self) -> list[str]:
        return [
            f"P2 FlexZones: {len(self._group_bays)} bays across "
            f"{len(self.cfg.windows)} schedule windows"
        ]
