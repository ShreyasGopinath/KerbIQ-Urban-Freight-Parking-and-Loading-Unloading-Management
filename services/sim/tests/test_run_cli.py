"""In-process tests for the single-run entry point (engine/run.py) and the
demo-run registry. Worker processes run these paths in production, so
coverage would otherwise miss them."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from kerbiq.api.demo_registry import register_demo_runs
from kerbiq.api.store import RunStore
from kerbiq.config import SimParams
from kerbiq.engine import run as run_mod
from kerbiq.engine.scenario import Scenario

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "services/sim/data/processed"
INPUTS = (DATA / "network.graphml", DATA / "kerb_inventory.geojson", DATA / "deliveries.parquet")


@pytest.fixture(scope="module")
def params() -> SimParams:
    return SimParams.load(ROOT / "config/params.yaml")


def test_run_one_writes_outputs_and_is_deterministic(tmp_path: Path, params: SimParams) -> None:
    sc = Scenario.load(ROOT / "scenarios/offpeak.yaml")
    k1 = run_mod.run_one(sc, params, 3, *INPUTS, tmp_path / "a")
    k2 = run_mod.run_one(sc, params, 3, *INPUTS, tmp_path / "b")
    assert k1 == k2
    for f in (
        "kpis.json",
        "events.parquet",
        "trajectories.parquet",
        "timeseries.parquet",
        "scenario_card.json",
    ):
        assert (tmp_path / "a" / f).exists(), f
    card = json.loads((tmp_path / "a/scenario_card.json").read_text())
    assert card["seed"] == 3 and card["scenario_name"] == "offpeak"


def test_enforcement_override_scales_fine_probability(
    tmp_path: Path, params: SimParams, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: dict[str, SimParams] = {}
    real = run_mod.Simulation

    def capture(G: object, state: object, p: SimParams, *a: object, **k: object) -> object:
        seen["p"] = p
        return real(G, state, p, *a, **k)  # type: ignore[arg-type]

    monkeypatch.setattr(run_mod, "Simulation", capture)
    sc = Scenario.load(ROOT / "scenarios/combined_example.yaml")
    run_mod.run_one(sc, params, 1, *INPUTS, tmp_path)
    assert sc.enforcement is not None
    expected = min(
        1.0, params.enforcement.fine_probability_per_min * sc.enforcement.intensity_scale
    )
    assert seen["p"].enforcement.fine_probability_per_min == pytest.approx(expected)
    assert seen["p"].enforcement.fine_amount_inr == sc.enforcement.fine_amount_inr


def test_cli_main_prints_kpis(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    argv = [
        "run",
        "--scenario",
        str(ROOT / "scenarios/baseline.yaml"),
        "--seed",
        "1",
        "--out",
        str(tmp_path),
        "--params",
        str(ROOT / "config/params.yaml"),
        "--graph",
        str(INPUTS[0]),
        "--kerb",
        str(INPUTS[1]),
        "--deliveries",
        str(INPUTS[2]),
    ]
    monkeypatch.setattr(sys, "argv", argv)
    run_mod.main()
    out = capsys.readouterr().out
    assert "Run complete" in out and "dp_minutes_total" in out


def test_demo_registry_scans_snapshot_layout(tmp_path: Path) -> None:
    demo = tmp_path / "demo"
    for d in (
        demo / "baseline",
        demo / "batches/baseline/seed_1",
        demo / "batches/baseline/seed_2",
        demo / "pareto/trial_7",
    ):
        d.mkdir(parents=True)
        (d / "kpis.json").write_text("{}")
    (demo / "batches/baseline/seed_x").mkdir()
    (demo / "empty").mkdir()
    store = RunStore(ROOT, runs_dir=tmp_path)
    assert register_demo_runs(store, demo) == 3
    runs = {r["run_id"]: r for r in store.list_runs()}
    assert json.loads(runs["demo_batch_baseline"]["seeds_json"]) == [1, 2]
    assert runs["demo_pareto_7"]["scenario_name"] == "pareto_trial_7"
    assert register_demo_runs(store, tmp_path / "missing") == 0


def test_demo_snapshot_unpacks_once(tmp_path: Path) -> None:
    import tarfile

    from kerbiq.api.demo_snapshot import ARCHIVE, ensure_demo_runs

    src = tmp_path / "src/demo/baseline"
    src.mkdir(parents=True)
    (src / "kpis.json").write_text("{}")
    repo = tmp_path / "repo"
    (repo / ARCHIVE).parent.mkdir(parents=True)
    with tarfile.open(repo / ARCHIVE, "w:xz") as tf:
        tf.add(tmp_path / "src/demo", arcname="demo")
    runs = tmp_path / "runs"
    assert ensure_demo_runs(repo, runs) is True
    assert (runs / "demo/baseline/kpis.json").exists()
    assert ensure_demo_runs(repo, runs) is False  # already there
    assert ensure_demo_runs(tmp_path / "no_archive", tmp_path / "r2") is False
