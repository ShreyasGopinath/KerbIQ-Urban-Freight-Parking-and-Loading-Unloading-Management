"""Scenario loading, policy composition validation, and scenario card generation."""

from __future__ import annotations

import hashlib
import json
import subprocess
from pathlib import Path
from typing import Any, Literal

import yaml
from pydantic import BaseModel, Field, model_validator

from kerbiq.engine.enforcement import EnforcementOverride
from kerbiq.policies.base import Policy
from kerbiq.policies.baseline import P0Baseline
from kerbiq.policies.composer import PolicyComposer
from kerbiq.policies.dynamic_pricing import DynamicPricingParams, P4DynamicPricing
from kerbiq.policies.flex_zones import FlexZonesParams, P2FlexZones
from kerbiq.policies.micro_hub import MicroHubParams, P6MicroHub
from kerbiq.policies.offpeak import OffPeakParams, P5OffPeakIncentive
from kerbiq.policies.reservation import P3Reservation, ReservationParams
from kerbiq.policies.static_zones import P1StaticZones, StaticZonesParams

PolicyType = Literal[
    "baseline",
    "static_zones",
    "flex_zones",
    "reservation",
    "dynamic_pricing",
    "offpeak",
    "micro_hub",
]

_POLICY_PARAM_MODELS: dict[str, type[BaseModel]] = {
    "static_zones": StaticZonesParams,
    "flex_zones": FlexZonesParams,
    "reservation": ReservationParams,
    "dynamic_pricing": DynamicPricingParams,
    "offpeak": OffPeakParams,
    "micro_hub": MicroHubParams,
}


class PolicySpec(BaseModel):
    """Validated policy entry inside a composable scenario YAML."""

    type: PolicyType
    params: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def _validate_policy_params(self) -> "PolicySpec":
        if self.type == "baseline":
            if self.params:
                raise ValueError("baseline policy does not accept parameters")
            return self
        model_cls = _POLICY_PARAM_MODELS[self.type]
        unknown = set(self.params.keys()) - set(model_cls.model_fields.keys())
        if unknown:
            raise ValueError(
                f"Unknown parameters for policy {self.type!r}: {sorted(unknown)}"
            )
        validated = model_cls.model_validate(self.params)
        self.params = validated.model_dump()
        return self


VehicleClass = Literal["handcart", "cargobike", "goods3w", "lcv", "mcv"]


class BayOverride(BaseModel):
    """Edit one kerb bay before the run (e.g. "What if I convert this bay?").

    Applied to the inventory before policies, so policies can still adjust it.
    Fields left as None keep the inventory value.
    """

    bay_id: str = Field(min_length=1, max_length=120)
    legal_flag: Literal[0, 1] | None = Field(
        default=None, description="1 = loading bay, 0 = no-stopping kerb",
    )
    allowed_classes: list[VehicleClass] | None = None
    price_per_hour: float | None = Field(default=None, ge=0.0, le=1000.0)


class Scenario(BaseModel):
    """Scenario file schema supporting single or composed policies."""

    name: str
    description: str = ""
    policy: str = "baseline"
    policies: list[PolicySpec] = Field(default_factory=list)
    enforcement: EnforcementOverride | None = None
    params_override: dict[str, Any] = Field(default_factory=dict)
    bay_overrides: list[BayOverride] = Field(default_factory=list)

    @classmethod
    def load(cls, path: Path | str) -> "Scenario":
        with open(path) as fh:
            raw = yaml.safe_load(fh)
        return cls.model_validate(raw)


def build_policy(scenario: Scenario) -> Policy:
    """Instantiate a Policy (or PolicyComposer) from a validated Scenario."""
    specs = list(scenario.policies)
    if not specs:
        if scenario.policy == "baseline":
            return P0Baseline()
        specs = [PolicySpec(type=scenario.policy)]  # type: ignore[arg-type]

    instances: list[Policy] = []
    for spec in specs:
        if spec.type == "baseline":
            instances.append(P0Baseline())
        elif spec.type == "static_zones":
            instances.append(P1StaticZones(StaticZonesParams.model_validate(spec.params)))
        elif spec.type == "flex_zones":
            instances.append(P2FlexZones(FlexZonesParams.model_validate(spec.params)))
        elif spec.type == "reservation":
            instances.append(P3Reservation(ReservationParams.model_validate(spec.params)))
        elif spec.type == "dynamic_pricing":
            instances.append(P4DynamicPricing(DynamicPricingParams.model_validate(spec.params)))
        elif spec.type == "offpeak":
            instances.append(P5OffPeakIncentive(OffPeakParams.model_validate(spec.params)))
        elif spec.type == "micro_hub":
            instances.append(P6MicroHub(MicroHubParams.model_validate(spec.params)))

    if len(instances) == 1:
        return instances[0]
    return PolicyComposer(instances)


def config_sha256(params_dict: dict[str, Any]) -> str:
    """Stable hash of the fully-resolved parameters."""
    serialised = json.dumps(params_dict, sort_keys=True, default=str)
    return hashlib.sha256(serialised.encode()).hexdigest()


def git_sha() -> str:
    try:
        return subprocess.check_output(
            ["git", "rev-parse", "HEAD"], stderr=subprocess.DEVNULL, text=True,
        ).strip()
    except (subprocess.CalledProcessError, FileNotFoundError):
        return "nogit"


def describe_scenario(scenario: Scenario, policy: Policy | None = None) -> list[str]:
    """Produce a human-readable list of changes introduced by this scenario."""
    lines: list[str] = []
    if scenario.description:
        lines.append(scenario.description)
    if policy is not None:
        lines.extend(policy.describe())
    if scenario.enforcement is not None:
        enf = scenario.enforcement
        parts = [f"intensity_scale={enf.intensity_scale:.2f}"]
        if enf.fine_amount_inr is not None:
            parts.append(f"fine={enf.fine_amount_inr:.0f} INR")
        if enf.n_patrol_units > 0 or enf.patrol_units:
            n_u = len(enf.patrol_units) if enf.patrol_units else enf.n_patrol_units
            parts.append(f"patrol_units={n_u}")
        if enf.force_depart_on_fine:
            parts.append("force_depart_on_fine=True")
        lines.append("Enforcement: " + ", ".join(parts))
    if not lines:
        lines.append("Baseline P0: free kerb, sparse enforcement, no policy overrides.")
    return lines


def apply_bay_overrides(bays: dict[str, Any], overrides: list[BayOverride]) -> None:
    """Apply scenario bay overrides to BayState objects in place.

    Raises ValueError for a bay id that is not in the inventory, so a typo
    can never silently produce an unchanged run.
    """
    for o in overrides:
        bay = bays.get(o.bay_id)
        if bay is None:
            raise ValueError(f"bay_overrides: unknown bay_id {o.bay_id!r}")
        if o.legal_flag is not None:
            bay.legal_flag = int(o.legal_flag)
        if o.allowed_classes is not None:
            bay.allowed_classes = list(o.allowed_classes)
        if o.price_per_hour is not None:
            bay.price_per_hour = float(o.price_per_hour)


def scenario_sha256(scenario: Scenario) -> str:
    """Hash of the validated scenario (policies, parameters, overrides)."""
    blob = json.dumps(scenario.model_dump(mode="json"), sort_keys=True, default=str)
    return hashlib.sha256(blob.encode()).hexdigest()


def policy_param_schemas() -> dict[str, dict[str, Any]]:
    """JSON schema of each policy's parameter model, keyed by policy type."""
    return {k: m.model_json_schema() for k, m in _POLICY_PARAM_MODELS.items()}


def build_scenario_card(
    scenario: Scenario,
    seed: int,
    params_dict: dict[str, Any],
    start_ts: str,
    wall_time_s: float,
    policy: Policy | None = None,
) -> dict[str, Any]:
    return {
        "scenario_name": scenario.name,
        "description": scenario.description,
        "policy": scenario.policy if not scenario.policies else [p.type for p in scenario.policies],
        "summary": describe_scenario(scenario, policy),
        "seed": seed,
        "config_sha256": config_sha256(params_dict),
        "scenario_sha256": scenario_sha256(scenario),
        # Full validated scenario, so costs/overrides can be recovered from any run.
        "scenario": scenario.model_dump(mode="json"),
        "git_sha": git_sha(),
        "start_ts": start_ts,
        "wall_time_s": wall_time_s,
    }
