"""P4 DynamicPricing: adjust kerb price every 15 min toward a target occupancy band."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, Field, model_validator

from kerbiq.engine.state import bay_capacity
from kerbiq.policies.base import BayRule, Policy

if TYPE_CHECKING:
    from kerbiq.engine.state import SimState
    from kerbiq.engine.vehicle import Vehicle


class DynamicPricingParams(BaseModel):
    """Validated parameters for P4 DynamicPricing."""

    interval_s: int = Field(default=900, ge=60, le=3600)
    min_price_inr: float = Field(default=0.0, ge=0.0)
    max_price_inr: float = Field(default=100.0, ge=0.0)
    step_inr: float = Field(default=10.0, gt=0.0)
    target_occ_low: float = Field(default=0.50, ge=0.0, le=1.0)
    target_occ_high: float = Field(default=0.80, ge=0.0, le=1.0)
    initial_price_inr: float = Field(default=10.0, ge=0.0)

    @model_validator(mode="after")
    def _check_bounds(self) -> "DynamicPricingParams":
        if self.min_price_inr > self.max_price_inr:
            raise ValueError("min_price_inr must be <= max_price_inr")
        if self.target_occ_low > self.target_occ_high:
            raise ValueError("target_occ_low must be <= target_occ_high")
        return self


class P4DynamicPricing(Policy):
    """Adjusts bay prices every 15 min toward a target occupancy band [low, high]."""

    name = "dynamic_pricing"

    def __init__(self, cfg: DynamicPricingParams | None = None) -> None:
        self.cfg = cfg or DynamicPricingParams()
        self._current_price: float = min(
            max(self.cfg.initial_price_inr, self.cfg.min_price_inr),
            self.cfg.max_price_inr,
        )
        self._last_update_bucket: int = -1
        self.price_trajectory: list[tuple[float, float, float]] = []
        # (t_s, price_inr_per_hr, occupancy_frac)

    def on_tick(self, state: "SimState") -> None:
        bucket = int(state.t_now // self.cfg.interval_s)
        if bucket == self._last_update_bucket:
            return
        self._last_update_bucket = bucket

        legal_bays = [b for b in state.bays.values() if b.legal_flag == 1]
        if not legal_bays:
            return

        total_occ = sum(len(b.occupants) for b in legal_bays)
        total_cap = sum(max(bay_capacity(b), 1) for b in legal_bays)
        occ_frac = total_occ / max(total_cap, 1)

        if occ_frac > self.cfg.target_occ_high:
            self._current_price = min(
                self.cfg.max_price_inr, self._current_price + self.cfg.step_inr
            )
        elif occ_frac < self.cfg.target_occ_low:
            self._current_price = max(
                self.cfg.min_price_inr, self._current_price - self.cfg.step_inr
            )

        for b in legal_bays:
            b.price_per_hour = self._current_price

        self.price_trajectory.append((state.t_now, self._current_price, occ_frac))

    def bay_rules(self, t: float) -> dict[str, BayRule]:  # noqa: ARG002
        return {}

    def price(self, bay_id: str, t: float, state: "SimState") -> float:  # noqa: ARG002
        if bay_id in state.bays and state.bays[bay_id].legal_flag == 1:
            return self._current_price
        return 0.0

    def admission(self, vehicle: "Vehicle", bay_id: str, t: float) -> bool:  # noqa: ARG002
        return True

    def describe(self) -> list[str]:
        return [
            f"P4 DynamicPricing: [{self.cfg.min_price_inr:.0f}, "
            f"{self.cfg.max_price_inr:.0f}] INR/h, "
            f"step={self.cfg.step_inr:.0f}, target_occ=[{self.cfg.target_occ_low:.2f}, "
            f"{self.cfg.target_occ_high:.2f}]"
        ]
