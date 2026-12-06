"""Smoke and determinism tests for the Optuna NSGA-II policy optimiser."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from kerbiq.optimise.runner import SimAssets
from kerbiq.optimise.study import run_nsga2_study
from tests.engine_fixture import make_graph, make_params


def _fixture_assets() -> SimAssets:
    import geopandas as gpd
    from shapely.geometry import LineString

    G = make_graph()
    kerb_gdf = gpd.GeoDataFrame(
        [
            {
                "bay_id": "b1",
                "edge_u": 1,
                "edge_v": 2,
                "edge_key": 0,
                "side": "L",
                "length_m": 6.0,
                "legal_flag": 1,
                "allowed_classes": ["lcv", "goods3w", "cargobike"],
                "price_per_hour": 0.0,
                "cap_lcv": 1,
                "cap_goods3w": 1,
                "cap_cargobike": 2,
                "geometry": LineString([(47.0, 1.5), (53.0, 1.5)]),
            }
        ],
        geometry="geometry",
        crs="EPSG:32643",
    )
    deliveries = pd.DataFrame([
        {
            "delivery_id": i,
            "poi_id": f"poi_{i}",
            "edge_u": 1,
            "edge_v": 2,
            "edge_key": 0,
            "offset_m": 50.0,
            "arrival_time_s": float(60 + i * 120),
            "dwell_s": 180.0,
            "vehicle_class": "lcv" if i % 2 == 0 else "goods3w",
        }
        for i in range(6)
    ])
    return SimAssets(G=G, kerb_gdf=kerb_gdf, deliveries=deliveries, depot_node=1)


def test_nsga2_smoke_and_determinism(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[3]
    assets = _fixture_assets()
    params = make_params()

    res1 = run_nsga2_study(
        root,
        n_trials=5,
        n_seeds=3,
        budget_cap_inr=25000.0,
        sampler_seed=123,
        study_name="smoke_1",
        storage_path=tmp_path / "s1.db",
        out_pareto_path=tmp_path / "p1.json",
        assets=assets,
        params=params,
    )
    res2 = run_nsga2_study(
        root,
        n_trials=5,
        n_seeds=3,
        budget_cap_inr=25000.0,
        sampler_seed=123,
        study_name="smoke_2",
        storage_path=tmp_path / "s2.db",
        out_pareto_path=tmp_path / "p2.json",
        assets=assets,
        params=params,
    )

    assert res1["n_trials_total"] == 5
    assert res1["n_pareto"] >= 1
    assert "scenario_yaml" in res1["pareto_front"][0]
    assert res1["pareto_front"] == res2["pareto_front"]
