"""Simulation state containers: edges, bays, vehicles."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from kerbiq.engine.vehicle import EdgeKey, Vehicle


@dataclass
class TrajectoryEntry:
    """Trajectory metadata and point list for one vehicle.

    Stored compactly: metadata fields (class, poi) are set once at first
    ``_traj`` call; ``points`` grows as the vehicle traverses the network.
    """

    cls: str            # vehicle class (handcart, lcv, …)
    poi_id: str         # destination POI identifier
    points: list[tuple[float, float, float, int]] = field(default_factory=list)
    # points: (t_s, x_proj, y_proj, VehicleState int)


@dataclass
class EdgeState:
    key: EdgeKey
    length_m: float
    speed_kmh: float
    lanes: int
    c_base_veh_h: float
    highway: str
    t0_s: float = 0.0              # free-flow travel time

    v_est_veh_h: float = 0.0       # EMA of observed flow
    last_exit_t: float = -1.0      # last edge-exit time (for EMA increment)
    dp_count: int = 0              # current double-parked vehicles
    dp_blockage: float = 0.0       # summed blockage factor (pre-cap)
    cum_vehicle_seconds: float = 0.0  # for timeseries aggregation


@dataclass
class BayState:
    bay_id: str
    edge_u: int
    edge_v: int
    edge_key: int
    side: str
    length_m: float
    legal_flag: int
    allowed_classes: list[str]
    centroid_x: float
    centroid_y: float
    price_per_hour: float
    capacity_by_class: dict[str, int]
    occupants: list[int] = field(default_factory=list)      # vehicle_ids
    occupied_veh_seconds: float = 0.0                       # for utilisation KPI


def bay_capacity(bay: BayState) -> int:
    """Physical capacity of a bay in vehicles.

    ``capacity_by_class`` lists alternatives (e.g. 3 handcarts OR 1 LCV), not
    additive slots, and the engine admits a vehicle only while
    ``len(occupants) < cap[cls]``. So a bay never holds more than its largest
    single-class capacity; summing the classes overstates supply.
    """
    return max(bay.capacity_by_class.values(), default=0)


@dataclass
class SimState:
    t_now: float
    rng: np.random.Generator
    edges: dict[EdgeKey, EdgeState]
    bays: dict[str, BayState]
    vehicles: dict[int, Vehicle]
    # Spatial index for bay lookup — list of (bay_id, edge_key, x, y)
    bay_coords: list[tuple[str, EdgeKey, float, float]] = field(default_factory=list)
    # Collected rows for outputs (grown during run, drained at end)
    event_log: list[dict[str, Any]] = field(default_factory=list)
    trajectory_log: dict[int, TrajectoryEntry] = field(default_factory=dict)
