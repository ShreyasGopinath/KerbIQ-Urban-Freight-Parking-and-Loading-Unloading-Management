"""Contract tests: bay profile, busiest bays, impact report, docs."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from kerbiq.api.app import create_app

ROOT = Path(__file__).resolve().parents[3]


def _run(c: TestClient, body: dict[str, object]) -> str:
    rid: str = c.post("/runs", json=body).json()["run_id"]
    for _ in range(400):
        if c.get(f"/runs/{rid}").json()["status"] in ("completed", "failed"):
            return rid
        time.sleep(0.25)
    raise AssertionError("run did not finish")


def test_bay_profile_busiest_and_impact(tmp_path: Path) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        a = _run(c, {"scenario_name": "baseline", "seeds": [1, 2, 3]})
        b = _run(c, {"scenario_name": "offpeak", "seeds": [1, 2, 3]})

        busy = c.get(f"/runs/{a}/bays-busiest", params={"limit": 3}).json()
        assert busy["n_seeds"] == 3 and len(busy["bays"]) == 3
        top = busy["bays"][0]
        assert top["stops_per_day"] >= busy["bays"][-1]["stops_per_day"]

        prof = c.get(f"/runs/{a}/bays/{top['bay_id']}/profile").json()
        assert prof["legal"] is True and prof["capacity"] >= 1
        assert len(prof["heatmap"]) == 3
        assert all(len(r) == len(prof["hours"]) for r in prof["heatmap"])
        # Conservation: heatmap minutes == class minutes (both over all seeds, per day).
        heat_total = sum(map(sum, prof["heatmap"])) / 3
        # heatmap cells are rounded to 0.01 min
        assert abs(heat_total - sum(prof["class_minutes"].values())) <= 0.005 * len(prof["hours"])
        assert abs(sum(prof["class_stops"].values()) - top["stops_per_day"]) < 1e-9
        assert all(s["t_end"] >= s["t_start"] for s in prof["timeline"])
        assert c.get(f"/runs/{a}/bays/not_a_bay/profile").status_code == 404

        imp = c.get("/impact", params={"a": a, "b": b}).json()
        assert imp["method"] == "paired" and imp["n_seeds"] == 3
        assert imp["costs"][a]["total"] == 2000.0  # baseline: enforcement at intensity 1
        m = imp["metrics"]["vhl"]
        assert abs(m["effect"] - (m["a_mean"] - m["b_mean"])) < 1e-9  # positive = hours saved
        assert len(imp["cards"][b]["scenario_sha256"]) == 64


def test_docs_whitelist(tmp_path: Path) -> None:
    with TestClient(create_app(root=ROOT, runs_dir=tmp_path)) as c:
        assert "Assumptions" in c.get("/docs/assumptions").json()["markdown"]
        assert c.get("/docs/..%2FCLAUDE").status_code == 404
        assert c.get("/docs/secrets").status_code == 404
