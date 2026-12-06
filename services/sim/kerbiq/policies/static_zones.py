"""P1 StaticZones: convert N bays nearest to highest-demand clusters into loading bays."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, Field

from kerbiq.policies.base import BayRule, Policy

if TYPE_CHECKING:
    from kerbiq.config import SimParams
    from kerbiq.engine.state import SimState
    from kerbiq.engine.vehicle import EdgeKey, Vehicle


class StaticZonesParams(BaseModel):
    """Validated parameters for P1 StaticZones."""

    n_bays: int = Field(default=10, ge=1, le=5000)
    selection_rule: Literal["highest_demand", "illegal_first"] = "highest_demand"
    allowed_classes: list[str] = Field(
        default_factory=lambda: ["goods3w", "lcv", "mcv", "cargobike"]
    )
    price_per_hour: float = Field(default=0.0, ge=0.0)


class P1StaticZones(Policy):
    """Converts N bays near highest-demand edges into dedicated legal loading zones."""

    name = "static_zones"

    def __init__(self, cfg: StaticZonesParams | None = None) -> None:
        self.cfg = cfg or StaticZonesParams()
        self._selected_bays: set[str] = set()
        self._rules: dict[str, BayRule] = {}

    def preprocess_vehicles(self, state: "SimState", params: "SimParams") -> None:  # noqa: ARG002
        edge_demand: dict[EdgeKey, int] = {}
        for v in state.vehicles.values():
            edge_demand[v.dest_edge] = edge_demand.get(v.dest_edge, 0) + 1

        # Rank edges by delivery demand descending
        hot_edges = sorted(edge_demand.items(), key=lambda kv: (-kv[1], kv[0]))
        hot_coords: list[tuple[float, float, int]] = []
        for ek, cnt in hot_edges[:20]:
            # Approximate edge coordinate from any bay on that edge, or skip
            bays_on_edge = [
                b for b in state.bays.values() if (b.edge_u, b.edge_v, b.edge_key) == ek
            ]
            if bays_on_edge:
                hot_coords.append((bays_on_edge[0].centroid_x, bays_on_edge[0].centroid_y, cnt))

        def _score(bay_id: str) -> tuple[int, float, str]:
            bay = state.bays[bay_id]
            ek = (bay.edge_u, bay.edge_v, bay.edge_key)
            # Prefer converting illegal bays if rule == "illegal_first", else all bays
            is_illegal = self.cfg.selection_rule == "illegal_first" and bay.legal_flag == 0
            illegal_prio = 0 if is_illegal else 1
            if hot_coords:
                min_dist = min(
                    math.hypot(bay.centroid_x - hx, bay.centroid_y - hy) / max(cnt, 1)
                    for hx, hy, cnt in hot_coords
                )
            else:
                min_dist = -float(edge_demand.get(ek, 0))
            return (illegal_prio, min_dist, bay_id)

        candidates = sorted(state.bays.keys(), key=_score)
        chosen = candidates[: min(self.cfg.n_bays, len(candidates))]
        self._selected_bays = set(chosen)
        self._rules = {
            bid: BayRule(
                allowed_classes=list(self.cfg.allowed_classes),
                price_per_hour=self.cfg.price_per_hour,
                active=True,
            )
            for bid in chosen
        }
        # Apply immediately at t=0
        for bid, rule in self._rules.items():
            bay = state.bays[bid]
            bay.legal_flag = 1
            bay.allowed_classes = list(rule.allowed_classes)
            bay.price_per_hour = rule.price_per_hour
            # Ensure capacity_by_class has at least 1 slot for newly permitted classes
            for cls in rule.allowed_classes:
                if bay.capacity_by_class.get(cls, 0) <= 0:
                    bay.capacity_by_class[cls] = 1

    def bay_rules(self, t: float) -> dict[str, BayRule]:  # noqa: ARG002
        return dict(self._rules)

    def price(self, bay_id: str, t: float, state: "SimState") -> float:  # noqa: ARG002
        if bay_id in self._rules:
            return self._rules[bay_id].price_per_hour
        return state.bays[bay_id].price_per_hour if bay_id in state.bays else 0.0

    def admission(self, vehicle: "Vehicle", bay_id: str, t: float) -> bool:  # noqa: ARG002
        if bay_id in self._rules:
            return vehicle.cls in self._rules[bay_id].allowed_classes
        return True

    def describe(self) -> list[str]:
        return [
            f"P1 StaticZones: {len(self._selected_bays)} dedicated loading bays "
            f"(rule={self.cfg.selection_rule}, classes={self.cfg.allowed_classes}, "
            f"price={self.cfg.price_per_hour:.0f} INR/h)"
        ]
