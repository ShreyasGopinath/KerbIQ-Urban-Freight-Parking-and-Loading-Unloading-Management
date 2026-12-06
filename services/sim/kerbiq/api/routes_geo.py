"""Static study-area layers (network, kerb, POIs) and the demo bundle index."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import pandas as pd
from fastapi import APIRouter, Depends, Query
from shapely import wkt
from shapely.geometry import Point

from kerbiq.api.paths import (
    get_root,
    get_store,
    load_model_cached,
    processed_dir,
    require_file,
    run_record,
)
from kerbiq.api.schemas import (
    SCENARIO_NAME_PATTERN,
    DemoBundleResponse,
    KerbResponse,
    NetworkResponse,
    PoiFeature,
    PointGeometry,
    PoiProperties,
    PoisResponse,
    StudyAreaResponse,
)
from kerbiq.api.store import RunStore
from kerbiq.config import SimParams
from kerbiq.engine.scenario import Scenario

router = APIRouter()
Root = Annotated[Path, Depends(get_root)]
Store = Annotated[RunStore, Depends(get_store)]

DEMO_PREFIX = "demo_"
DEMO_DEFAULT = "demo_baseline"


@router.get("/network", response_model=NetworkResponse)
async def get_network(root: Root) -> NetworkResponse:
    path = require_file(processed_dir(root) / "network_edges.geojson",
                        "network_edges.geojson not found")
    return load_model_cached(path, NetworkResponse)


@router.get("/kerb", response_model=KerbResponse)
async def get_kerb(
    root: Root,
    scenario: Annotated[str | None, Query(pattern=SCENARIO_NAME_PATTERN)] = None,
) -> KerbResponse:
    path = require_file(processed_dir(root) / "kerb_inventory.geojson",
                        "kerb_inventory.geojson not found")
    data = load_model_cached(path, KerbResponse)
    if scenario:
        sc_path = root / "scenarios" / f"{scenario}.yaml"
        if sc_path.exists():
            sc = Scenario.load(sc_path)
            data = data.model_copy(update={
                "scenario_policy": sc.policy if not sc.policies else [p.type for p in sc.policies]
            })
    return data


@router.get("/pois", response_model=PoisResponse)
async def get_pois(root: Root) -> PoisResponse:
    """Points of interest with their modelled delivery demand (deliveries/day)."""
    path = require_file(processed_dir(root) / "pois.parquet", "pois.parquet not found")
    df = pd.read_parquet(path)
    feats: list[PoiFeature] = []
    for rec in df.to_dict(orient="records"):
        geom = wkt.loads(str(rec["geometry_wkt"]))
        pt = geom if isinstance(geom, Point) else geom.centroid
        feats.append(PoiFeature(
            type="Feature",
            properties=PoiProperties(
                poi_id=str(rec["poi_id"]), name=str(rec["name"]),
                category=str(rec["category"]),
                delivery_rate_per_day=float(rec["delivery_rate_per_day"]),
            ),
            geometry=PointGeometry(type="Point", coordinates=[float(pt.x), float(pt.y)]),
        ))
    return PoisResponse(type="FeatureCollection", features=feats)


@router.get("/study-area", response_model=StudyAreaResponse)
async def get_study_area(root: Root) -> StudyAreaResponse:
    """Centre and radius from which the OSM network was extracted."""
    net = SimParams.load(root / "config/params.yaml").network
    return StudyAreaResponse(
        centre_lon=net.study_centre_lon, centre_lat=net.study_centre_lat,
        radius_m=float(net.study_radius_m),
    )


@router.get("/demo", response_model=DemoBundleResponse)
async def get_demo(store: Store) -> DemoBundleResponse:
    """Completed precomputed demo runs whose output folders exist on disk."""
    runs = [
        run_record(r)
        for r in store.list_runs()
        if str(r["run_id"]).startswith(DEMO_PREFIX)
        and r["status"] == "completed"
        and Path(r["out_dir"]).exists()
    ]
    if not runs:
        return DemoBundleResponse(available=False)
    runs.sort(key=lambda r: (r.run_id != DEMO_DEFAULT, r.run_id))
    return DemoBundleResponse(available=True, default_run_id=runs[0].run_id, runs=runs)


__all__ = ["router"]
