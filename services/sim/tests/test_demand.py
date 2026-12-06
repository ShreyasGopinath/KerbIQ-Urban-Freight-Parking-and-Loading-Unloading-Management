"""Tests for demand generation: schema, seed reproducibility, dwell clipping."""

from __future__ import annotations

from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
from shapely.geometry import Point

from kerbiq.config import (
    ChoiceParams,
    CongestionParams,
    DemandParams,
    DwellParams,
    EconomicsParams,
    EmissionsParams,
    EnforcementParams,
    KerbParams,
    NetworkParams,
    PoiParams,
    SimParams,
    VehicleFootprint,
    VehiclesParams,
)
from kerbiq.data.demand import SCHEMA, build_demand


def _make_params(seed: int = 42) -> SimParams:
    return SimParams(
        network=NetworkParams(study_centre_lat=12.985, study_centre_lon=77.610),
        kerb=KerbParams(),
        vehicles=VehiclesParams(
            footprints={"lcv": VehicleFootprint(length_m=5.0, width_m=1.9)}
        ),
        dwell=DwellParams(
            lognormal_params={
                "lcv": {"mu": 4.0, "sigma": 0.6},
                "goods3w": {"mu": 3.0, "sigma": 0.6},
            },
            dwell_min_clip_min=1.0,
            dwell_max_clip_min=240.0,
        ),
        demand=DemandParams(
            seed=seed,
            demand_scale=1.0,
            delivery_rates_per_day={"grocery": 4.0, "other": 2.0},
            tod_profiles={"other": [0.25, 0.25, 0.25, 0.25]},
            vehicle_class_shares={"default": {"lcv": 0.6, "goods3w": 0.4}},
        ),
        poi=PoiParams(),
        choice=ChoiceParams(),
        congestion=CongestionParams(),
        enforcement=EnforcementParams(),
        emissions=EmissionsParams(),
        economics=EconomicsParams(),
    )


def _make_pois(n: int = 5) -> gpd.GeoDataFrame:
    rows = []
    for i in range(n):
        rows.append({
            "poi_id": f"poi_{i}",
            "category": "grocery",
            "delivery_rate_per_day": 4.0,
            "edge_u": 1,
            "edge_v": 2,
            "edge_key": 0,
            "offset_m": float(i * 10),
            "geometry": Point(77.61 + i * 0.001, 12.985),
        })
    return gpd.GeoDataFrame(rows, geometry="geometry", crs="EPSG:4326")


def test_schema_columns(tmp_path: Path) -> None:
    params = _make_params()
    pois = _make_pois(5)
    rng = np.random.default_rng(42)
    df = build_demand(params, pois, rng, cache_path=tmp_path / "del.parquet")
    expected_cols = {f.name for f in SCHEMA}
    assert expected_cols.issubset(set(df.columns))


def test_seed_reproducibility(tmp_path: Path) -> None:
    params = _make_params(seed=99)
    pois = _make_pois(5)

    df1 = build_demand(params, pois, np.random.default_rng(99), cache_path=tmp_path / "d1.parquet")
    df2 = build_demand(params, pois, np.random.default_rng(99), cache_path=tmp_path / "d2.parquet")
    pd.testing.assert_frame_equal(df1.reset_index(drop=True), df2.reset_index(drop=True))


def test_dwell_within_bounds(tmp_path: Path) -> None:
    params = _make_params()
    pois = _make_pois(10)
    rng = np.random.default_rng(42)
    df = build_demand(params, pois, rng, cache_path=tmp_path / "d.parquet")
    min_s = params.dwell.dwell_min_clip_min * 60
    max_s = params.dwell.dwell_max_clip_min * 60
    assert (df["dwell_s"] >= min_s).all()
    assert (df["dwell_s"] <= max_s).all()


def test_arrival_times_sorted(tmp_path: Path) -> None:
    params = _make_params()
    pois = _make_pois(5)
    df = build_demand(params, pois, cache_path=tmp_path / "d.parquet")
    assert df["arrival_time_s"].is_monotonic_increasing


def test_total_deliveries_plausible(tmp_path: Path) -> None:
    """With 5 POIs at 4 deliveries/day each, expect ~20 total (Poisson)."""
    params = _make_params()
    pois = _make_pois(5)
    totals = []
    for seed in range(20):
        rng = np.random.default_rng(seed)
        df = build_demand(params, pois, rng, cache_path=tmp_path / f"d_{seed}.parquet")
        totals.append(len(df))
    mean_total = sum(totals) / len(totals)
    # Expected: 5 POIs × 4 deliveries = 20; allow generous range
    assert 5 < mean_total < 60


def test_empty_pois_returns_empty_df(tmp_path: Path) -> None:
    params = _make_params()
    pois = gpd.GeoDataFrame(
        columns=["poi_id", "category", "delivery_rate_per_day",
                 "edge_u", "edge_v", "edge_key", "offset_m", "geometry"],
        geometry="geometry", crs="EPSG:4326",
    )
    df = build_demand(params, pois, cache_path=tmp_path / "empty.parquet")
    assert len(df) == 0
