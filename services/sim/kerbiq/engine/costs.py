"""Programme cost of a scenario (INR/day), from params.economics.programme_costs.

One definition for every scenario, so "net city benefit" means the same in
the optimiser, the Impact Report and Compare:

  static zones      n_bays x static_bay_inr_per_day
  flex zones        n_bays x flex_bay_inr_per_day
  reservation       reservation_system_inr_per_day (if adoption > 1%)
  micro-hub         consolidation_share x micro_hub_inr_per_day_full_share
  enforcement       intensity x enforcement_inr_per_day_per_intensity
                    (intensity 1.0 = today's city enforcement when not overridden)
  dynamic pricing, off-peak discounts: no programme cost (discounts are a
  choice incentive in the model, not a cash outlay).
"""

from __future__ import annotations

from kerbiq.config import EconomicsParams
from kerbiq.engine.scenario import Scenario

RESERVATION_MIN_ADOPTION = 0.01  # below this no booking system is operated
HUB_MIN_SHARE = 0.01


def programme_cost(sc: Scenario, econ: EconomicsParams) -> dict[str, float]:
    c = econ.programme_costs
    parts: dict[str, float] = {}
    for p in sc.policies:
        if p.type == "static_zones":
            parts["static_zones"] = float(p.params.get("n_bays", 0)) * c.static_bay_inr_per_day
        elif p.type == "flex_zones":
            parts["flex_zones"] = float(p.params.get("n_bays", 0)) * c.flex_bay_inr_per_day
        elif p.type == "reservation":
            adopt = float(p.params.get("adoption_rate", 0.0))
            on = adopt > RESERVATION_MIN_ADOPTION
            parts["reservation"] = c.reservation_system_inr_per_day if on else 0.0
        elif p.type == "micro_hub":
            share = float(p.params.get("consolidation_share", 0.0))
            hub = share > HUB_MIN_SHARE
            parts["micro_hub"] = share * c.micro_hub_inr_per_day_full_share if hub else 0.0
    intensity = sc.enforcement.intensity_scale if sc.enforcement is not None else 1.0
    parts["enforcement"] = intensity * c.enforcement_inr_per_day_per_intensity
    parts["total"] = sum(v for k, v in parts.items())
    return parts


__all__ = ["programme_cost"]
