"""P6 MicroHub: consolidate freight at a micro-hub and deliver by cargobike/handcart."""

from __future__ import annotations

from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

from kerbiq.policies.base import BayRule, Policy

if TYPE_CHECKING:
    from kerbiq.config import SimParams
    from kerbiq.engine.state import SimState
    from kerbiq.engine.vehicle import Vehicle


class MicroHubParams(BaseModel):
    """Validated parameters for P6 MicroHub."""

    consolidation_share: float = Field(default=0.35, ge=0.0, le=1.0)
    last_mile_class: Literal["cargobike", "handcart"] = "cargobike"
    dwell_scale: float = Field(default=0.4, gt=0.0, le=1.0)
    hub_handling_s: float = Field(default=120.0, ge=0.0, le=3600.0)
    hub_cost_inr: float = Field(default=30.0, ge=0.0)
    eligible_classes: list[str] = Field(default_factory=lambda: ["lcv", "mcv", "goods3w"])


class P6MicroHub(Policy):
    """Consolidates a share of truck/3W deliveries into micro-hub cargobike/handcart trips."""

    name = "micro_hub"

    def __init__(self, cfg: MicroHubParams | None = None) -> None:
        self.cfg = cfg or MicroHubParams()
        self.n_consolidated: int = 0

    def preprocess_vehicles(self, state: "SimState", params: "SimParams") -> None:
        self.n_consolidated = 0
        if self.cfg.consolidation_share <= 0.0:
            return
        min_dwell_s = params.dwell.dwell_min_clip_min * 60.0
        for v in state.vehicles.values():
            if v.cls not in self.cfg.eligible_classes:
                continue
            if state.rng.random() < self.cfg.consolidation_share:
                v.cls = self.cfg.last_mile_class
                v.dwell_s = max(min_dwell_s, v.dwell_s * self.cfg.dwell_scale)
                v.scheduled_s = min(
                    float(params.engine.sim_end_s - 60),
                    v.scheduled_s + self.cfg.hub_handling_s,
                )
                v.hub_cost_inr += self.cfg.hub_cost_inr
                self.n_consolidated += 1

    def bay_rules(self, t: float) -> dict[str, BayRule]:  # noqa: ARG002
        return {}

    def price(self, bay_id: str, t: float, state: "SimState") -> float:  # noqa: ARG002
        return state.bays[bay_id].price_per_hour if bay_id in state.bays else 0.0

    def admission(self, vehicle: "Vehicle", bay_id: str, t: float) -> bool:  # noqa: ARG002
        return True

    def describe(self) -> list[str]:
        return [
            f"P6 MicroHub: share={self.cfg.consolidation_share:.0%}, "
            f"last_mile={self.cfg.last_mile_class}, dwell_scale={self.cfg.dwell_scale:.2f}, "
            f"hub_handling={self.cfg.hub_handling_s:.0f}s, consolidated={self.n_consolidated}"
        ]
