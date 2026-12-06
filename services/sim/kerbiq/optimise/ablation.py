"""Component attribution for composite scenarios by exact Shapley values.

A composite scenario combines policy components (each `policies:` entry, plus
the scenario's enforcement override if any). For every subset S of the k
components we simulate the scenario containing only S (the empty set is the
baseline), averaged over seeds. The contribution of component i to a KPI is
its Shapley value

    phi_i = sum over S not containing i of  |S|! (k-|S|-1)! / k!  * (v(S + i) - v(S))

so contributions are independent of the order components are added, and they
sum exactly to v(all) - v(empty) (efficiency). With k components this needs
2^k scenario variants (16 for k = 4).
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Callable, Sequence
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from kerbiq.config import SimParams
from kerbiq.engine.scenario import PolicySpec, Scenario

ENFORCEMENT = "enforcement"
ABLATION_KPIS = (
    "dp_minutes_total", "mean_delay_s", "co2_kg", "compliance_rate", "veh_hours_lost", "fines_inr",
)


def components(sc: Scenario) -> list[str]:
    """Component names of a scenario: its policy types, then 'enforcement' if overridden."""
    if sc.policies:
        names = [str(p.type) for p in sc.policies]
    else:
        names = [sc.policy] if sc.policy != "baseline" else []
    if sc.enforcement is not None:
        names.append(ENFORCEMENT)
    return names


def subset_scenario(sc: Scenario, members: Sequence[str]) -> Scenario:
    """The scenario restricted to `members` (other components removed)."""
    keep = set(members)
    pols: list[PolicySpec] = [p for p in sc.policies if p.type in keep]
    return Scenario(
        name=f"{sc.name}__{'+'.join(members) or 'none'}",
        description=f"Ablation of {sc.name}: {', '.join(members) or 'no components (baseline)'}",
        policy="baseline",
        policies=pols,
        enforcement=sc.enforcement if ENFORCEMENT in keep else None,
        params_override=sc.params_override,
    )


def shapley(comps: Sequence[str], value: Callable[[frozenset[str]], float]) -> dict[str, float]:
    """Exact Shapley values of `value` over the subsets of `comps`."""
    k = len(comps)
    out: dict[str, float] = {}
    for c in comps:
        others = [x for x in comps if x != c]
        phi = 0.0
        for r in range(k):
            w = math.factorial(r) * math.factorial(k - r - 1) / math.factorial(k)
            for s in itertools.combinations(others, r):
                fs = frozenset(s)
                phi += w * (value(fs | {c}) - value(fs))
        out[c] = phi
    return out


def _run_subset(args: tuple[str, dict[str, Any], int]) -> dict[str, float]:
    root_str, sc_dict, seed = args
    from kerbiq.optimise.runner import load_assets, run_in_memory

    root = Path(root_str)
    cal = root / "config/params.calibrated.yaml"
    params = SimParams.load(cal if cal.exists() else root / "config/params.yaml")
    kpis, _ = run_in_memory(load_assets(root), Scenario.model_validate(sc_dict), params, seed)
    return {k: float(kpis[k]) for k in ABLATION_KPIS}


def run_ablation(
    root: Path, scenario: Scenario, seeds: Sequence[int], workers: int = 2,
) -> dict[str, Any]:
    """Simulate all 2^k subsets over `seeds`; return subset means and Shapley values per KPI."""
    comps = components(scenario)
    subsets = [
        frozenset(s) for r in range(len(comps) + 1) for s in itertools.combinations(comps, r)
    ]
    jobs = [
        (str(root), subset_scenario(scenario, [c for c in comps if c in s]).model_dump(), seed)
        for s in subsets
        for seed in seeds
    ]
    with ProcessPoolExecutor(max_workers=workers) as ex:
        results = list(ex.map(_run_subset, jobs))
    means: dict[frozenset[str], dict[str, float]] = {}
    n = len(seeds)
    for i, s in enumerate(subsets):
        rows = results[i * n:(i + 1) * n]
        means[s] = {k: float(np.mean([r[k] for r in rows])) for k in ABLATION_KPIS}
    def value_fn(kpi: str) -> Callable[[frozenset[str]], float]:
        return lambda s: means[s][kpi]

    phi = {k: shapley(comps, value_fn(k)) for k in ABLATION_KPIS}
    return {
        "scenario": scenario.name,
        "components": comps,
        "kpis": list(ABLATION_KPIS),
        "seeds": list(seeds),
        "subsets": [{"members": [c for c in comps if c in s], "means": means[s]} for s in subsets],
        "shapley": phi,
        "baseline": means[frozenset()],
        "full": means[frozenset(comps)],
    }


__all__ = ["components", "subset_scenario", "shapley", "run_ablation", "ABLATION_KPIS"]
