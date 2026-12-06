"""Copilot guardrails: model scope, secret screening and proposal validation.

The copilot may only express what the simulation can represent: the scenario
schema (policies, enforcement, per-bay overrides) within its ranges and the
copilot caps in ``config/params.yaml`` (``copilot.limits``). Anything else
(weather, accidents, other districts, arbitrary model parameters) is refused or
turned into a clarifying question, never approximated.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

from pydantic import ValidationError

from kerbiq.config import CopilotLimits
from kerbiq.engine.scenario import Scenario

# Phenomena the mesoscopic model does not represent. Matched as whole words.
OUT_OF_SCOPE: dict[str, str] = {
    r"rain\w*|monsoon|flood\w*|weather|storm\w*|heat ?wave": "weather",
    r"accident\w*|crash\w*|collision\w*": "traffic incidents",
    r"festival\w*|diwali|ramzan|ramadan|christmas|eid": "special events",
    r"metro|bus(es)?|public transport|pedestrian\w*|cyclists?": "other road users and transit",
    r"electric|ev|evs|charging": "vehicle powertrains",
    r"strike|protest\w*|bandh": "disruptions",
    r"mumbai|delhi|chennai|hyderabad|pune|kolkata"
    r"|koramangala|indiranagar|whitefield": "other areas",
}
_SCOPE_RE = [(re.compile(rf"\b({p})\b", re.IGNORECASE), what) for p, what in OUT_OF_SCOPE.items()]

# Strings that look like credentials (provider keys, bearer tokens, long hex/base64).
_SECRET_RE = re.compile(
    r"(sk-[A-Za-z0-9_-]{16,}|gsk_[A-Za-z0-9]{16,}|sk-or-[A-Za-z0-9_-]{16,}"
    r"|(?:api[_-]?key|token|secret|password)\s*[:=]\s*\S{8,}"
    r"|\b[A-Fa-f0-9]{40,}\b|\b[A-Za-z0-9+/]{48,}={0,2})"
)

MODEL_SCOPE = (
    "KerbIQ simulates one weekday (06:00-22:00) of goods deliveries around Commercial "
    "Street, Shivajinagar: delivery vehicles (handcarts, cargo bikes, goods three-wheelers, "
    "light and medium trucks), loading bays, double- and footpath parking, congestion, "
    "emissions and kerb policies (loading zones, flex zones, reservations, dynamic pricing, "
    "off-peak incentives, micro-hubs, enforcement, per-bay changes)."
)


def scope_refusal(question: str) -> str | None:
    """A refusal message if the question needs something the model does not represent."""
    hits = sorted({what for rx, what in _SCOPE_RE if rx.search(question)})
    if not hits:
        return None
    return (
        f"I can't answer that with KerbIQ: the simulation does not model {', '.join(hits)}. "
        f"{MODEL_SCOPE} I can explore a related kerb policy question instead."
    )


def contains_secret(text: str) -> bool:
    """True if the text looks like it contains a credential (it is then never sent or logged)."""
    return bool(_SECRET_RE.search(text))


@dataclass
class ProposalCheck:
    """Outcome of validating a model-proposed scenario."""

    scenario: Scenario | None
    errors: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.scenario is not None and not self.errors


ALLOWED_KEYS = {"name", "description", "policies", "enforcement", "bay_overrides", "rationale"}


def _fmt_pydantic(exc: ValidationError) -> list[str]:
    out = []
    for e in exc.errors()[:8]:
        loc = ".".join(str(p) for p in e.get("loc", ()))
        out.append(f"{loc or 'scenario'}: {e.get('msg', 'invalid')}")
    return out


def _cap_errors(sc: Scenario, lim: CopilotLimits) -> list[str]:
    errs: list[str] = []

    def cap(path: str, value: Any, hi: float) -> None:
        if isinstance(value, (int, float)) and value > hi:
            errs.append(
                f"{path}: {value} exceeds the copilot limit {hi} (model not calibrated beyond it)"
            )

    for i, p in enumerate(sc.policies):
        pre = f"policies.{i}.params"
        prm = p.params
        cap(f"{pre}.n_bays", prm.get("n_bays"), lim.max_bays_per_policy)
        for k in ("price_per_hour", "max_price_inr", "min_price_inr", "initial_price_inr"):
            cap(f"{pre}.{k}", prm.get(k), lim.max_price_inr_per_hr)
        for k in ("booking_fee_inr", "overstay_penalty_inr", "hub_cost_inr"):
            cap(f"{pre}.{k}", prm.get(k), lim.max_fee_inr)
        for j, w in enumerate(prm.get("discount_windows") or []):
            if isinstance(w, dict):
                cap(
                    f"{pre}.discount_windows.{j}.discount_inr_per_hr",
                    w.get("discount_inr_per_hr"),
                    lim.max_price_inr_per_hr,
                )
    if sc.enforcement is not None:
        e = sc.enforcement.model_dump()
        cap("enforcement.intensity_scale", e.get("intensity_scale"), lim.max_enforcement_intensity)
        cap("enforcement.fine_amount_inr", e.get("fine_amount_inr"), lim.max_fine_inr)
        cap("enforcement.n_patrol_units", e.get("n_patrol_units"), lim.max_patrol_units)
    for i, o in enumerate(sc.bay_overrides):
        cap(f"bay_overrides.{i}.price_per_hour", o.price_per_hour, lim.max_price_inr_per_hr)
    return errs


def check_proposal(
    args: dict[str, Any], limits: CopilotLimits, known_bays: set[str] | None = None
) -> ProposalCheck:
    """Validate a propose_scenario call: whitelist keys, Pydantic schema, copilot caps, bay ids."""
    unknown = sorted(set(args) - ALLOWED_KEYS)
    if unknown:
        return ProposalCheck(None, [f"{k}: not a settable scenario field" for k in unknown])
    raw = {k: v for k, v in args.items() if k != "rationale"}
    raw.setdefault("name", "copilot_proposal")
    if not raw.get("policies") and not raw.get("enforcement") and not raw.get("bay_overrides"):
        return ProposalCheck(
            None, ["policies: propose at least one policy, enforcement change or bay change"]
        )
    for i, p in enumerate(raw.get("policies") or []):
        if isinstance(p, dict) and p.get("type") == "baseline":
            return ProposalCheck(
                None, [f"policies.{i}.type: 'baseline' is the reference, not a policy to add"]
            )
    try:
        sc = Scenario.model_validate(raw)
    except ValidationError as exc:
        return ProposalCheck(None, _fmt_pydantic(exc))
    errs = _cap_errors(sc, limits)
    if known_bays is not None:
        errs += [
            f"bay_overrides.{i}.bay_id: unknown bay {o.bay_id!r}"
            for i, o in enumerate(sc.bay_overrides)
            if o.bay_id not in known_bays
        ]
    return ProposalCheck(None if errs else sc, errs)
