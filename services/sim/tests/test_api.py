"""API contract tests using FastAPI TestClient (backed by httpx)."""

from __future__ import annotations

import time
from pathlib import Path

from fastapi.testclient import TestClient

from kerbiq.api.app import create_app


def _make_client(tmp_path: Path) -> TestClient:
    root = Path(__file__).resolve().parents[3]
    app = create_app(root=root, runs_dir=tmp_path)
    return TestClient(app)


def r_net_features(client: TestClient) -> list[object]:
    feats: list[object] = client.get("/network").json()["features"]
    return feats


def test_demo_bundle_lists_registered_runs(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[3]
    run_dir = tmp_path / "demo_baseline"
    run_dir.mkdir()
    app = create_app(root=root, runs_dir=tmp_path)
    app.state.store.register_existing_run("demo_baseline", "baseline", [1], run_dir)
    app.state.store.register_existing_run("demo_offpeak", "offpeak", [1], tmp_path / "missing")
    with TestClient(app) as client:
        body = client.get("/demo").json()
    assert body["available"] is True
    assert body["default_run_id"] == "demo_baseline"
    assert [r["run_id"] for r in body["runs"]] == ["demo_baseline"]


def test_health_and_static_endpoints(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        r = client.get("/health")
        assert r.status_code == 200
        assert r.json()["status"] == "ok"

        r_net = client.get("/network")
        assert r_net.status_code == 200
        assert "features" in r_net.json()

        r_kerb = client.get("/kerb")
        assert r_kerb.status_code == 200
        assert "features" in r_kerb.json()

        r_poi = client.get("/pois")
        assert r_poi.status_code == 200
        feats = r_poi.json()["features"]
        assert len(feats) > 0
        assert feats[0]["geometry"]["type"] == "Point"
        assert feats[0]["properties"]["delivery_rate_per_day"] >= 0

        r_area = client.get("/study-area")
        assert r_area.status_code == 200
        assert r_area.json()["radius_m"] > 0

        r_demo = client.get("/demo")  # empty registry in tmp runs dir
        assert r_demo.status_code == 200
        assert r_demo.json()["available"] is False

        r_sc = client.get("/scenarios")
        assert r_sc.status_code == 200
        names = {s["name"] for s in r_sc.json()["scenarios"]}
        assert "baseline" in names


def test_validate_scenario_valid_and_invalid(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        ok = client.post(
            "/scenarios/validate",
            json={"yaml_text": "name: test\npolicy: baseline\n"},
        )
        assert ok.status_code == 200
        assert ok.json()["valid"] is True

        bad = client.post(
            "/scenarios/validate",
            json={
                "scenario": {
                    "name": "bad",
                    "policies": [{"type": "reservation", "params": {"adoption_rate": 2.0}}],
                }
            },
        )
        assert bad.status_code == 200
        assert bad.json()["valid"] is False
        assert len(bad.json()["errors"]) >= 1


def test_run_lifecycle_websocket_and_outputs(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        r_post = client.post("/runs", json={"scenario_name": "baseline", "seeds": [1]})
        assert r_post.status_code == 200
        run_id = r_post.json()["run_id"]

        # WebSocket receives status updates until completed
        with client.websocket_connect(f"/ws/runs/{run_id}") as ws:
            seen_statuses: list[str] = []
            for _ in range(40):
                msg = ws.receive_json()
                seen_statuses.append(msg["status"])
                if msg["status"] in ("completed", "failed"):
                    break
            assert seen_statuses[-1] == "completed"

        r_list = client.get("/runs")
        assert r_list.status_code == 200
        assert any(r["run_id"] == run_id for r in r_list.json())

        r_det = client.get(f"/runs/{run_id}")
        assert r_det.status_code == 200
        det = r_det.json()
        assert det["status"] == "completed"
        assert det["kpis"]["n_vehicles_served"] > 0
        assert det["scenario_card"]["scenario_name"] == "baseline"

        r_ts = client.get(f"/runs/{run_id}/timeseries")
        assert r_ts.status_code == 200
        assert len(r_ts.json()["bins"]) > 0

        r_traj = client.get(f"/runs/{run_id}/trajectories")
        assert r_traj.status_code == 200
        assert r_traj.json()["n_vehicles"] > 0
        v0 = r_traj.json()["vehicles"][0]
        assert len(v0["lon"]) == len(v0["lat"]) == len(v0["t_s"])
        assert all(77.5 < x < 77.7 for x in v0["lon"]) and all(12.9 < y < 13.1 for y in v0["lat"])
        assert len(r_traj.content) < 15 * 1024 * 1024

        r_occ = client.get(f"/runs/{run_id}/bay-occupancy")
        assert r_occ.status_code == 200
        occ = r_occ.json()
        assert len(occ["bay_id"]) == len(occ["t_start"]) == len(occ["t_end"]) > 0
        assert all(b >= a for a, b in zip(occ["t_start"], occ["t_end"]))
        r_one = client.get(f"/runs/{run_id}/bays/{occ['bay_id'][0]}")
        assert len(r_one.json()["series"]) >= 1

        r_stops = client.get(f"/runs/{run_id}/stops")
        assert r_stops.status_code == 200
        st = r_stops.json()
        n = len(st["vehicle_id"])
        assert n > 0 and st["n_unlocated"] == 0
        assert all(len(st[k]) == n for k in ("mode", "t_start", "t_end", "lon", "lat"))
        assert all(77.5 < x < 77.7 for x in st["lon"]) and all(12.9 < y < 13.1 for y in st["lat"])
        assert st["mode"].count("legal") == len(occ["bay_id"])

        r_spd = client.get(f"/runs/{run_id}/edge-speeds")
        assert r_spd.status_code == 200
        spd = r_spd.json()
        assert len(spd["edges"]) == len(r_net_features(client))
        assert all(len(e["ratio"]) == len(spd["bin_start_s"]) for e in spd["edges"])
        assert all(
            e["flow"] is not None and len(e["flow"]) == len(e["ratio"]) for e in spd["edges"]
        )

        r_bay = client.get(f"/runs/{run_id}/bays/nonexistent_bay")
        assert r_bay.status_code == 200
        assert r_bay.json()["series"] == []


def test_optimize_endpoint_contract(tmp_path: Path) -> None:
    with _make_client(tmp_path) as client:
        r = client.post(
            "/optimize",
            json={"n_trials": 5, "n_seeds": 3, "budget_cap_inr": 25000.0, "sampler_seed": 7},
        )
        assert r.status_code == 200
        opt_id = r.json()["opt_id"]

        status = "running"
        for _ in range(480):  # up to 120 s: 15 full-day runs on a laptop
            g = client.get(f"/optimize/{opt_id}")
            assert g.status_code == 200
            status = g.json()["status"]
            if status in ("completed", "failed"):
                break
            time.sleep(0.25)
        assert status == "completed"
        assert len(g.json()["pareto_front"]) >= 1


def test_scenario_names_cannot_escape_scenarios_dir(tmp_path: Path) -> None:
    """Security regression: scenario names are restricted to [A-Za-z0-9_-]."""
    with _make_client(tmp_path) as client:
        r = client.post("/runs", json={"scenario_name": "../config/params", "seeds": [1]})
        assert r.status_code == 422
        r2 = client.get("/kerb", params={"scenario": "../../etc/passwd"})
        assert r2.status_code == 422
