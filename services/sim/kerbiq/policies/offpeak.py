"""P5 OffPeakIncentive: shift peak deliveries into discounted off-peak windows."""

from __future__ import annotations

from typing import TYPE_CHECKING

from pydantic import BaseModel, Field, model_validator

from kerbiq.policies.base import BayRule, Policy

if TYPE_CHECKING:
    from kerbiq.config import SimParams
    from kerbiq.engine.state import SimState
    from kerbiq.engine.vehicle import Vehicle


class DiscountWindow(BaseModel):
    """An off-peak time window offering a kerb fee discount (INR/hr)."""

    start_s: float = Field(ge=0.0, lt=86400.0)
    end_s: float = Field(gt=0.0, le=86400.0)
    discount_inr_per_hr: float = Field(default=20.0, ge=0.0)

    @model_validator(mode="after")
    def _check_order(self) -> "DiscountWindow":
        if self.start_s >= self.end_s:
            raise ValueError("DiscountWindow start_s must be < end_s")
        return self


class OffPeakParams(BaseModel):
    """Validated parameters for P5 OffPeakIncentive."""

    shift_fraction: float = Field(default=0.30, ge=0.0, le=1.0)
    discount_windows: list[DiscountWindow] = Field(
        default_factory=lambda: [
            DiscountWindow(start_s=21600.0, end_s=32400.0, discount_inr_per_hr=25.0),
            DiscountWindow(start_s=57600.0, end_s=64800.0, discount_inr_per_hr=25.0),
        ]
    )


class P5OffPeakIncentive(Policy):
    """Shifts a fraction of peak deliveries into discounted off-peak windows.

    Models the incentive both as:
    1. Shifted ``scheduled_s`` into the nearest configured discount window.
    2. A cost reduction (negative price offset) in the MNL parking choice
       during discount windows.
    """

    name = "offpeak"

    def __init__(self, cfg: OffPeakParams | None = None) -> None:
        self.cfg = cfg or OffPeakParams()
        self.n_shifted: int = 0

    def _in_discount_window(self, t: float) -> DiscountWindow | None:
        for w in self.cfg.discount_windows:
            if w.start_s <= t < w.end_s:
                return w
        return None

    def preprocess_vehicles(self, state: "SimState", params: "SimParams") -> None:  # noqa: ARG002
        self.n_shifted = 0
        if self.cfg.shift_fraction <= 0.0 or not self.cfg.discount_windows:
            return

        for v in state.vehicles.values():
            if self._in_discount_window(v.scheduled_s) is not None:
                continue  # already off-peak
            if state.rng.random() < self.cfg.shift_fraction:
                w = self.cfg.discount_windows[
                    int(state.rng.integers(0, len(self.cfg.discount_windows)))
                ]
                span = max(w.end_s - w.start_s - v.dwell_s, 60.0)
                v.scheduled_s = float(w.start_s + state.rng.random() * span)
                self.n_shifted += 1

    def bay_rules(self, t: float) -> dict[str, BayRule]:  # noqa: ARG002
        return {}

    def price(self, bay_id: str, t: float, state: "SimState") -> float:  # noqa: ARG002
        w = self._in_discount_window(t)
        if w is not None:
            return -w.discount_inr_per_hr
        return 0.0

    def admission(self, vehicle: "Vehicle", bay_id: str, t: float) -> bool:  # noqa: ARG002
        return True

    def describe(self) -> list[str]:
        return [
            f"P5 OffPeakIncentive: shift_fraction={self.cfg.shift_fraction:.0%}, "
            f"windows={len(self.cfg.discount_windows)}, shifted={self.n_shifted}"
        ]
