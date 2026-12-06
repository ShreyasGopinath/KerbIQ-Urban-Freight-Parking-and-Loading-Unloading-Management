"""Shapley attribution: efficiency, symmetry, null player, additivity, subsets."""

from __future__ import annotations

from pathlib import Path

import pytest

from kerbiq.engine.scenario import Scenario
from kerbiq.optimise.ablation import components, shapley, subset_scenario

ROOT = Path(__file__).resolve().parents[3]


def test_additive_game_gives_each_component_its_own_effect() -> None:
    effect = {"a": 3.0, "b": -1.0, "c": 0.0}
    phi = shapley(list(effect), lambda s: sum(effect[x] for x in s))
    assert phi == pytest.approx(effect)  # incl. null player c -> 0


def test_efficiency_and_symmetry_with_interaction() -> None:
    comps = ["a", "b", "c", "d"]

    def v(s: frozenset[str]) -> float:  # a and b only work together
        return 10.0 * ({"a", "b"} <= s) + 2.0 * ("c" in s)

    phi = shapley(comps, v)
    assert sum(phi.values()) == pytest.approx(v(frozenset(comps)) - v(frozenset()))
    assert phi["a"] == pytest.approx(phi["b"]) == pytest.approx(5.0)
    assert phi["c"] == pytest.approx(2.0)
    assert phi["d"] == pytest.approx(0.0)


def test_combined_example_components_and_subsets() -> None:
    sc = Scenario.load(ROOT / "scenarios/combined_example.yaml")
    comps = components(sc)
    assert comps == ["static_zones", "dynamic_pricing", "offpeak", "enforcement"]
    none = subset_scenario(sc, [])
    assert none.policies == [] and none.enforcement is None
    only = subset_scenario(sc, ["offpeak", "enforcement"])
    assert [p.type for p in only.policies] == ["offpeak"]
    assert only.enforcement == sc.enforcement
    full = subset_scenario(sc, comps)
    assert [p.type for p in full.policies] == [p.type for p in sc.policies]
