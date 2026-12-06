"""Contract tests for Policy Lab / Compare / Pareto endpoints."""

from __future__ import annotations

import json
import time
from pathlib import Path

from fastapi.testclient import TestClient

from kerbiq.api.app import create_app

ROOT = Path(__file__).resolve().parents[3]


def _wait(client: TestClient, run_id: str) -> dict[str, object]:
    for _ in range(240):
        d: dict[str, object] = client.get(f"/runs/{run_id}").json()
        if d["status"] in ("completed", "failed"):
            return d
        time.sleep(0.25)
    raise AssertionError("run did not finish")


def test_scenarios_expose_typed_policy_schemas(tmp_path: Path) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        body = c.get("/scenarios").json()
    ps = body["policy_schemas"]
    expected = {
        "static_zones", "dynamic_pricing", "offpeak", "reservation", "flex_zones", "micro_hub",
    }
    assert expected <= set(ps)
    assert "properties" in ps["dynamic_pricing"]


def test_builder_scenario_json_runs_and_summarises_seeds(tmp_path: Path) -> None:
    sc = {"name": "lab_test", "policies": [{"type": "offpeak", "params": {"shift_fraction": 0.2}}]}
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        bad_sc = {"name": "x", "policies": [{"type": "offpeak", "params": {"nope": 1}}]}
        bad = c.post("/runs", json={"scenario": bad_sc})
        assert bad.status_code == 422
        a = c.post("/runs", json={"scenario_name": "baseline", "seeds": [1, 2, 3]}).json()["run_id"]
        b = c.post("/runs", json={"scenario": sc, "seeds": [1, 2, 3]}).json()["run_id"]
        assert _wait(c, a)["status"] == "completed"
        det = _wait(c, b)
        assert det["status"] == "completed" and det["n_seeds_done"] == 3
        card = det["scenario_card"]
        assert isinstance(card, dict) and len(str(card["scenario_sha256"])) == 64
        summ = c.get(f"/runs/{b}/summary").json()
        k = summ["kpis"]["compliance_rate"]
        assert k["n"] == 3 and k["ci95"] is not None and k["ci95"] >= 0
        cmp = c.get("/compare", params={"a": a, "b": b}).json()["kpis"]["dp_minutes_total"]
        assert cmp["method"] == "paired" and cmp["n"] == 3
        assert abs(cmp["diff"] - (cmp["b_mean"] - cmp["a_mean"])) < 1e-9
        ts = c.get(f"/runs/{b}/timeseries").json()["bins"]
        assert all(x["co2_kg"] is not None for x in ts)


def test_economics_and_bad_compare_ids(tmp_path: Path) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        e = c.get("/economics").json()
        assert e["driver_vot_inr_per_hr"] > 0 and e["fuel_price_inr_per_l"] > 0
        assert c.get("/compare", params={"a": "../x", "b": "y"}).status_code == 422
        assert c.get("/compare", params={"a": "nope", "b": "nada"}).status_code == 404


def test_demo_pareto_and_ablation_when_precomputed(tmp_path: Path) -> None:
    demo = ROOT / "runs/demo"
    with TestClient(create_app(root=ROOT)) as c:
        if (demo / "pareto_front.json").exists() and (demo / "demo_optuna.db").exists():
            p = c.get("/demo/pareto").json()
            nums = [t["trial"] for t in p["trials"]]
            assert nums == sorted(nums) and p["n_trials"] == len(nums)
            front = json.loads((demo / "pareto_front.json").read_text())
            assert sum(t["pareto"] for t in p["trials"]) == len(front["pareto_front"])
        if (demo / "ablation.json").exists():
            ab = c.get("/demo/ablation").json()
            for kpi, contrib in ab["shapley"].items():  # efficiency
                assert abs(sum(contrib.values()) - (ab["full"][kpi] - ab["baseline"][kpi])) < 1e-6
