"""Per-run replay payloads: timeseries, trajectories, bay occupancy, edge speeds."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated, Any, Literal, NamedTuple

import numpy as np
import pandas as pd
from fastapi import APIRouter, Depends
from pyproj import Transformer

from kerbiq.api.paths import (
    get_root,
    get_store,
    load_json_cached,
    processed_dir,
    require_file,
    run_output_dir,
)
from kerbiq.api.schemas import (
    BayOccupancyIntervals,
    BayOccupancyResponse,
    CompactVehicleTrajectory,
    EdgeSpeedSeries,
    EdgeSpeedsResponse,
    StopsResponse,
    TimeseriesBin,
    TimeseriesResponse,
    TrajectoriesResponse,
)
from kerbiq.api.store import RunStore
from kerbiq.engine.events import EventType

router = APIRouter()
Store = Annotated[RunStore, Depends(get_store)]
Root = Annotated[Path, Depends(get_root)]

# Engine outputs are in UTM 43N (network.crs); the web map needs WGS84.
_TO_WGS84 = Transformer.from_crs("EPSG:32643", "EPSG:4326", always_xy=True)

_PARK_START = int(EventType.PARK_START)
_PARK_END = int(EventType.PARK_END)


def _sim_window(ts: pd.DataFrame) -> tuple[float, float, float]:
    """(start, end, bin_s) of a run, read from its own timeseries bins."""
    starts = ts["bin_start_s"].to_numpy(dtype=float)
    bin_s = float(starts[1] - starts[0]) if len(starts) > 1 else 300.0
    return float(starts[0]), float(starts[-1] + bin_s), bin_s


@router.get("/runs/{run_id}/timeseries", response_model=TimeseriesResponse)
async def get_timeseries(run_id: str, store: Store) -> TimeseriesResponse:
    path = require_file(run_output_dir(store, run_id) / "timeseries.parquet",
                        "Timeseries not ready")
    df = pd.read_parquet(path)
    _, _, bin_s = _sim_window(df)
    bins = [TimeseriesBin.model_validate(rec) for rec in df.to_dict(orient="records")]
    return TimeseriesResponse(run_id=run_id, bin_s=bin_s, bins=bins)


@router.get("/runs/{run_id}/trajectories", response_model=TrajectoriesResponse)
async def get_trajectories(run_id: str, store: Store) -> TrajectoriesResponse:
    path = require_file(run_output_dir(store, run_id) / "trajectories.parquet",
                        "Trajectories not ready")
    df = pd.read_parquet(path)
    vehicles: list[CompactVehicleTrajectory] = []
    for rec in df.to_dict(orient="records"):
        xs = [float(x) for x in rec["x"]]
        ys = [float(y) for y in rec["y"]]
        lon, lat = _TO_WGS84.transform(xs, ys)
        vehicles.append(CompactVehicleTrajectory(
            vehicle_id=int(rec["vehicle_id"]),
            vehicle_class=str(rec["vehicle_class"]),
            poi_id=str(rec["poi_id"]),
            t_s=[round(float(t), 1) for t in rec["t_s"]],
            x=[round(x, 2) for x in xs],
            y=[round(y, 2) for y in ys],
            lon=[round(float(v), 7) for v in lon],
            lat=[round(float(v), 7) for v in lat],
            state=[int(st) for st in rec["state"]],
        ))
    return TrajectoriesResponse(run_id=run_id, n_vehicles=len(vehicles), vehicles=vehicles)


@router.get("/runs/{run_id}/bays/{bay_id}", response_model=BayOccupancyResponse)
async def get_bay_occupancy(run_id: str, bay_id: str, store: Store) -> BayOccupancyResponse:
    path = require_file(run_output_dir(store, run_id) / "events.parquet", "Events not ready")
    df = pd.read_parquet(path)
    sub = df[df["bay_id"] == bay_id].sort_values("t") if "bay_id" in df.columns else df.iloc[0:0]
    occ = 0
    series: list[dict[str, Any]] = []
    for rec in sub.to_dict(orient="records"):
        ev_code = int(rec["event"])
        if ev_code == _PARK_START:
            occ += 1
        elif ev_code == _PARK_END:
            occ = max(0, occ - 1)
        series.append({"t_s": float(rec["t"]), "occupancy": occ,
                       "vehicle_id": int(rec["vehicle_id"])})
    return BayOccupancyResponse(run_id=run_id, bay_id=bay_id, series=series)


StopMode = Literal["legal", "double", "footpath"]
_MODES: tuple[StopMode, ...] = ("legal", "double", "footpath")


class Stop(NamedTuple):
    """One kerbside stop: a vehicle parked from t_start to t_end."""

    vehicle_id: int
    mode: StopMode
    bay_id: str | None
    t_start: float
    t_end: float


def stop_intervals(events: pd.DataFrame, sim_end_s: float) -> list[Stop]:
    """Pair each PARK_START with the same vehicle's next PARK_END.

    A vehicle still parked when the simulation ends is closed at sim_end_s.
    Ordered by start time, then vehicle id (deterministic).
    """
    ev = events[events["event"].isin([_PARK_START, _PARK_END])].sort_values(
        ["t"], kind="stable")
    has_bay = "bay_id" in ev.columns
    open_by_vid: dict[int, tuple[StopMode, str | None, float]] = {}
    out: list[Stop] = []
    for rec in ev.to_dict(orient="records"):
        vid = int(rec["vehicle_id"])
        if int(rec["event"]) == _PARK_START:
            bay = rec.get("bay_id") if has_bay else None
            mode = next((m for m in _MODES if m == rec.get("mode")), None)
            if mode is None:
                continue
            open_by_vid[vid] = (mode, bay if isinstance(bay, str) else None, float(rec["t"]))
        elif vid in open_by_vid:
            mode, bay, t0 = open_by_vid.pop(vid)
            out.append(Stop(vid, mode, bay, t0, float(rec["t"])))
    for vid, (mode, bay, t0) in sorted(open_by_vid.items()):
        out.append(Stop(vid, mode, bay, t0, sim_end_s))
    out.sort(key=lambda s: (s.t_start, s.vehicle_id))
    return out


def occupancy_intervals(
    events: pd.DataFrame, sim_end_s: float,
) -> tuple[list[str], list[int], list[float], list[float]]:
    """Legal-bay stops only, as columns (bay, vehicle, start, end).

    Runs recorded before bay_id logging existed yield no intervals.
    """
    legal = [s for s in stop_intervals(events, sim_end_s)
             if s.mode == "legal" and s.bay_id is not None]
    return (
        [s.bay_id for s in legal if s.bay_id is not None],
        [s.vehicle_id for s in legal],
        [s.t_start for s in legal],
        [s.t_end for s in legal],
    )


@router.get("/runs/{run_id}/bay-occupancy", response_model=BayOccupancyIntervals)
async def get_bay_occupancy_intervals(run_id: str, store: Store) -> BayOccupancyIntervals:
    """All legal-bay occupancy intervals of a run, columnar (compact for replay)."""
    out = run_output_dir(store, run_id)
    ts = pd.read_parquet(require_file(out / "timeseries.parquet", "Timeseries not ready"))
    events = pd.read_parquet(require_file(out / "events.parquet", "Events not ready"))
    t_start, t_end, _ = _sim_window(ts)
    bays, vids, t0s, t1s = occupancy_intervals(events, t_end)
    return BayOccupancyIntervals(
        run_id=run_id, sim_start_s=t_start, sim_end_s=t_end,
        bay_id=bays, vehicle_id=vids,
        t_start=[round(t, 1) for t in t0s], t_end=[round(t, 1) for t in t1s],
    )


@router.get("/runs/{run_id}/edge-speeds", response_model=EdgeSpeedsResponse)
async def get_edge_speeds(run_id: str, store: Store) -> EdgeSpeedsResponse:
    """Binned free-flow/BPR speed ratio per edge (see engine/edge_speeds.py)."""
    out = run_output_dir(store, run_id)
    ts = pd.read_parquet(require_file(out / "timeseries.parquet", "Timeseries not ready"))
    df = pd.read_parquet(require_file(
        out / "edge_speeds.parquet",
        "Edge speeds were not recorded for this run; re-run it to generate them",
    ))
    _, _, bin_s = _sim_window(ts)
    edges = [
        EdgeSpeedSeries(
            u=int(rec["edge_u"]), v=int(rec["edge_v"]), key=int(rec["edge_key"]),
            ratio=[None if np.isnan(r) else round(float(r), 4) for r in rec["speed_ratio"]],
            flow=(
                [None if np.isnan(f) else round(float(f), 1) for f in rec["flow_veh_h"]]
                if "flow_veh_h" in rec else None
            ),
        )
        for rec in df.to_dict(orient="records")
    ]
    return EdgeSpeedsResponse(
        run_id=run_id, bin_start_s=ts["bin_start_s"].astype(float).tolist(),
        bin_s=bin_s, edges=edges,
    )


@router.get("/runs/{run_id}/stops", response_model=StopsResponse)
async def get_stops(run_id: str, store: Store, root: Root) -> StopsResponse:
    """Every kerbside stop of a run (legal, double-parked, footpath), columnar.

    Location: the bay's centroid for legal stops; the vehicle's destination
    point (last trajectory point) for double-parked and footpath stops.
    """
    out = run_output_dir(store, run_id)
    ts = pd.read_parquet(require_file(out / "timeseries.parquet", "Timeseries not ready"))
    events = pd.read_parquet(require_file(out / "events.parquet", "Events not ready"))
    traj = pd.read_parquet(require_file(out / "trajectories.parquet", "Trajectories not ready"))
    _, t_end, _ = _sim_window(ts)
    stops = stop_intervals(events, t_end)

    dest_xy: dict[int, tuple[float, float]] = {}
    cls_by_vid: dict[int, str] = {}
    for rec in traj.to_dict(orient="records"):
        vid = int(rec["vehicle_id"])
        cls_by_vid[vid] = str(rec["vehicle_class"])
        if len(rec["x"]):
            dest_xy[vid] = (float(rec["x"][-1]), float(rec["y"][-1]))
    kerb = load_json_cached(processed_dir(root) / "kerb_inventory.geojson")
    bay_xy = {
        str(f["properties"]["bay_id"]):
            (float(f["properties"]["centroid_x"]), float(f["properties"]["centroid_y"]))
        for f in kerb["features"]
    }

    rows: list[tuple[Stop, float, float]] = []
    for s in stops:
        xy = bay_xy.get(s.bay_id) if s.bay_id is not None else dest_xy.get(s.vehicle_id)
        if xy is not None:
            rows.append((s, xy[0], xy[1]))
    lon, lat = _TO_WGS84.transform([r[1] for r in rows], [r[2] for r in rows])
    return StopsResponse(
        run_id=run_id,
        vehicle_id=[r[0].vehicle_id for r in rows],
        vehicle_class=[cls_by_vid.get(r[0].vehicle_id, "unknown") for r in rows],
        mode=[r[0].mode for r in rows],
        t_start=[round(r[0].t_start, 1) for r in rows],
        t_end=[round(r[0].t_end, 1) for r in rows],
        lon=[round(float(x), 7) for x in lon],
        lat=[round(float(y), 7) for y in lat],
        n_unlocated=len(stops) - len(rows),
    )


__all__ = ["router", "occupancy_intervals", "stop_intervals"]
