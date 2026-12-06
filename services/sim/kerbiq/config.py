"""Pydantic v2 configuration model for KerbIQ.

Loads config/params.yaml and validates all parameter ranges.
Every default lives in params.yaml; this module only enforces constraints.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import yaml
from pydantic import BaseModel, Field, field_validator, model_validator

# ── Leaf models ───────────────────────────────────────────────────────────────

class VehicleFootprint(BaseModel):
    length_m: Annotated[float, Field(gt=0, le=20)]
    width_m: Annotated[float, Field(gt=0, le=5)]


class DwellLognormal(BaseModel):
    """Lognormal parameters for dwell time in minutes."""
    mu: Annotated[float, Field(gt=0)]
    sigma: Annotated[float, Field(gt=0)]


# ── Section models ────────────────────────────────────────────────────────────

class NetworkParams(BaseModel):
    study_centre_lat: Annotated[float, Field(ge=-90, le=90)]
    study_centre_lon: Annotated[float, Field(ge=-180, le=180)]
    study_radius_m: Annotated[float, Field(ge=100, le=5000)] = 700
    crs: str = "EPSG:32643"
    highway_speed_kmh: dict[str, float] = {}
    highway_lanes_default: dict[str, int] = {}
    highway_base_cap_veh_h_per_lane: dict[str, float] = {}


class KerbParams(BaseModel):
    bay_length_m: Annotated[float, Field(ge=2, le=20)] = 6.0
    junction_buffer_m: Annotated[float, Field(ge=5, le=50)] = 15.0
    legal_share: Annotated[float, Field(ge=0, le=1)] = 0.6
    excluded_highway_types: list[str] = ["motorway", "trunk", "motorway_link", "trunk_link"]
    allowed_classes_default: list[str] = ["goods3w", "lcv", "mcv", "cargobike"]
    min_residual_bay_m: Annotated[float, Field(gt=0)] = 1.0


class VehiclesParams(BaseModel):
    footprints: dict[str, VehicleFootprint] = {}


class DwellParams(BaseModel):
    lognormal_params: dict[str, DwellLognormal] = {}
    dwell_min_clip_min: Annotated[float, Field(gt=0)] = 1.0
    dwell_max_clip_min: Annotated[float, Field(gt=0)] = 240.0

    @model_validator(mode="after")
    def _clip_order(self) -> "DwellParams":
        if self.dwell_min_clip_min >= self.dwell_max_clip_min:
            raise ValueError("dwell_min_clip_min must be less than dwell_max_clip_min")
        return self


class DemandParams(BaseModel):
    seed: int = 42
    demand_scale: Annotated[float, Field(gt=0, le=10)] = 1.0
    delivery_rates_per_day: dict[str, float] = {}
    tod_profiles: dict[str, list[float]] = {}
    vehicle_class_shares: dict[str, dict[str, float]] = {}

    @field_validator("delivery_rates_per_day")
    @classmethod
    def _rates_positive(cls, v: dict[str, float]) -> dict[str, float]:
        for cat, rate in v.items():
            if rate < 0:
                raise ValueError(f"delivery_rates_per_day[{cat!r}] must be >= 0, got {rate}")
        return v

    @field_validator("tod_profiles")
    @classmethod
    def _profiles_sum_to_one(cls, v: dict[str, list[float]]) -> dict[str, list[float]]:
        for cat, weights in v.items():
            if any(w < 0 for w in weights):
                raise ValueError(f"tod_profiles[{cat!r}] contains negative weights")
            total = sum(weights)
            if not (0.99 <= total <= 1.01):
                raise ValueError(f"tod_profiles[{cat!r}] weights sum to {total:.4f}, expected 1.0")
        return v

    @field_validator("vehicle_class_shares")
    @classmethod
    def _shares_sum_to_one(cls, v: dict[str, dict[str, float]]) -> dict[str, dict[str, float]]:
        for cat, shares in v.items():
            total = sum(shares.values())
            if not (0.99 <= total <= 1.01):
                raise ValueError(
                    f"vehicle_class_shares[{cat!r}] sums to {total:.4f}, expected 1.0"
                )
        return v


class PoiParams(BaseModel):
    osm_shop_tags: list[str] = []
    osm_amenity_tags: list[str] = []
    tag_to_category: dict[str, str] = {}


class ChoiceParams(BaseModel):
    walk_time_coeff: float = -0.05
    price_coeff: float = -0.10
    occupancy_coeff: float = -1.5
    walk_radius_m: Annotated[float, Field(gt=0, le=1000)] = 150.0
    patience_s: Annotated[float, Field(gt=0, le=3600)] = 180.0
    cruise_speed_kmh: Annotated[float, Field(gt=0, le=60)] = 10.0
    wait_coeff: float = -0.02
    double_park_coeff: float = -0.5
    footpath_park_coeff: float = -2.0
    max_search_retries: Annotated[int, Field(ge=0, le=20)] = 3
    walk_speed_m_s: Annotated[float, Field(gt=0, le=3)] = 1.3
    cruise_wait_step_s: Annotated[float, Field(gt=0, le=600)] = 60.0


class CongestionParams(BaseModel):
    bpr_alpha: Annotated[float, Field(gt=0, le=1)] = 0.15
    bpr_beta: Annotated[float, Field(gt=1, le=10)] = 4.0
    blockage_cap: Annotated[float, Field(gt=0, lt=1)] = 0.9
    double_park_blockage_factor: dict[str, Annotated[float, Field(ge=0, le=1)]] = {}
    background_flow_tod: list[Annotated[float, Field(ge=0, le=1)]] = [0.35, 0.25, 0.40, 0.40]
    delay_reference_speed_kmh: Annotated[float, Field(gt=0, le=80)] = 25.0


class EngineParams(BaseModel):
    sim_start_s: Annotated[int, Field(ge=0, lt=86400)] = 21600
    sim_end_s: Annotated[int, Field(gt=0, le=86400)] = 79200
    state_refresh_s: Annotated[int, Field(gt=0, le=600)] = 10
    enforcement_tick_s: Annotated[int, Field(gt=0, le=3600)] = 60
    timeseries_bin_s: Annotated[int, Field(gt=0, le=3600)] = 300
    ema_tau_s: Annotated[float, Field(gt=0)] = 300.0
    routing_cache_bucket_s: Annotated[int, Field(gt=0, le=600)] = 10
    edge_speed_sample_s: Annotated[int, Field(gt=0, le=3600)] = 60

    @model_validator(mode="after")
    def _window_order(self) -> "EngineParams":
        if self.sim_start_s >= self.sim_end_s:
            raise ValueError("sim_start_s must be less than sim_end_s")
        return self


class EnforcementParams(BaseModel):
    fine_probability_per_min: Annotated[float, Field(ge=0, le=1)] = 0.005
    fine_amount_inr: Annotated[float, Field(ge=0)] = 500.0
    detection_radius_m: Annotated[float, Field(gt=0, le=2000)] = 100.0
    patrol_speed_kmh: Annotated[float, Field(gt=0, le=80)] = 15.0
    force_depart_on_fine: bool = False
    intensity_scale: Annotated[float, Field(ge=0, le=20)] = 1.0


class EmissionsParams(BaseModel):
    co2_g_per_km: dict[str, Annotated[float, Field(ge=0)]] = {}
    idling_co2_g_per_min: dict[str, Annotated[float, Field(ge=0)]] = {}


class ProgrammeCosts(BaseModel):
    """Daily programme costs of policy components (INR/day, amortised)."""

    static_bay_inr_per_day: Annotated[float, Field(ge=0)] = 200.0
    flex_bay_inr_per_day: Annotated[float, Field(ge=0)] = 60.0
    reservation_system_inr_per_day: Annotated[float, Field(ge=0)] = 1000.0
    micro_hub_inr_per_day_full_share: Annotated[float, Field(ge=0)] = 8000.0
    enforcement_inr_per_day_per_intensity: Annotated[float, Field(ge=0)] = 2000.0


class EconomicsParams(BaseModel):
    driver_vot_inr_per_hr: Annotated[float, Field(gt=0)] = 200.0
    default_price_inr_per_15min: Annotated[float, Field(ge=0)] = 0.0
    fuel_price_inr_per_l: Annotated[float, Field(gt=0, le=500)] = 90.0
    co2_kg_per_litre_fuel: Annotated[float, Field(gt=0, le=5)] = 2.68
    programme_costs: ProgrammeCosts = Field(default_factory=ProgrammeCosts)


# ── Root model ────────────────────────────────────────────────────────────────

class CopilotLimits(BaseModel):
    """Copilot-only caps on scenario values the schema leaves open-ended."""

    max_price_inr_per_hr: float = 200.0
    max_fine_inr: float = 5000.0
    max_bays_per_policy: int = 200
    max_enforcement_intensity: float = 5.0
    max_patrol_units: int = 10
    max_fee_inr: float = 500.0


class CopilotParams(BaseModel):
    """Settings for the AI Policy Copilot (assistant behaviour, not model dynamics)."""

    default_run_seeds: int = Field(default=5, ge=1, le=20)
    max_tool_rounds: int = Field(default=6, ge=1, le=20)
    request_timeout_s: float = Field(default=60.0, gt=0)
    run_timeout_s: float = Field(default=900.0, gt=0)
    max_tokens: int = Field(default=2048, ge=256)
    temperature: float = Field(default=0.2, ge=0.0, le=2.0)
    rate_limit_requests: int = Field(default=10, ge=1)
    rate_limit_window_s: float = Field(default=60.0, gt=0)
    verifier_rel_tol: float = Field(default=0.001, ge=0.0, le=0.1)
    limits: CopilotLimits = Field(default_factory=CopilotLimits)


class AuthParams(BaseModel):
    """Sign-in settings (access control, not model dynamics)."""

    token_ttl_h: float = Field(default=12.0, gt=0, le=168)
    login_attempts_per_window: int = Field(default=5, ge=1)
    login_window_s: float = Field(default=60.0, gt=0)


class SimParams(BaseModel):
    network: NetworkParams
    kerb: KerbParams = KerbParams()
    vehicles: VehiclesParams = VehiclesParams()
    dwell: DwellParams = DwellParams()
    demand: DemandParams = DemandParams()
    poi: PoiParams = PoiParams()
    choice: ChoiceParams = ChoiceParams()
    congestion: CongestionParams = CongestionParams()
    enforcement: EnforcementParams = EnforcementParams()
    emissions: EmissionsParams = EmissionsParams()
    economics: EconomicsParams = EconomicsParams()
    engine: EngineParams = EngineParams()
    copilot: CopilotParams = Field(default_factory=CopilotParams)
    auth: AuthParams = Field(default_factory=AuthParams)

    @classmethod
    def load(cls, path: Path | str) -> "SimParams":
        """Load and validate parameters from a YAML file."""
        with open(path) as fh:
            raw = yaml.safe_load(fh)
        return cls.model_validate(raw)
