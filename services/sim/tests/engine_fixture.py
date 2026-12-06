"""Tiny synthetic fixture used across engine tests.

4-node ring graph, 2 bays, 3 deliveries — tight enough to run in milliseconds.
"""

from __future__ import annotations

import networkx as nx
import numpy as np

from kerbiq.config import (
    ChoiceParams,
    CongestionParams,
    DemandParams,
    DwellParams,
    EconomicsParams,
    EmissionsParams,
    EnforcementParams,
    EngineParams,
    KerbParams,
    NetworkParams,
    PoiParams,
    SimParams,
    VehicleFootprint,
    VehiclesParams,
)
from kerbiq.engine.state import BayState, EdgeState, SimState
from kerbiq.engine.vehicle import Vehicle


def make_params(dp_blockage_lcv: float = 0.35) -> SimParams:
    return SimParams(
        network=NetworkParams(
            study_centre_lat=12.985, study_centre_lon=77.610, study_radius_m=500,
            highway_speed_kmh={"residential": 20},
            highway_lanes_default={"residential": 1},
            highway_base_cap_veh_h_per_lane={"residential": 400},
        ),
        kerb=KerbParams(),
        vehicles=VehiclesParams(footprints={
            "lcv": VehicleFootprint(length_m=5.0, width_m=1.9),
            "goods3w": VehicleFootprint(length_m=3.5, width_m=1.4),
        }),
        dwell=DwellParams(lognormal_params={
            "lcv": {"mu": 1.0, "sigma": 0.3},
            "goods3w": {"mu": 1.0, "sigma": 0.3},
        }),
        demand=DemandParams(seed=1, demand_scale=1.0),
        poi=PoiParams(),
        choice=ChoiceParams(walk_radius_m=100.0),
        congestion=CongestionParams(
            double_park_blockage_factor={
                "lcv": dp_blockage_lcv, "goods3w": 0.25,
            },
            background_flow_tod=[0.3, 0.3, 0.3],
        ),
        enforcement=EnforcementParams(),
        emissions=EmissionsParams(
            co2_g_per_km={"lcv": 185.0, "goods3w": 120.0},
            idling_co2_g_per_min={"lcv": 4.0, "goods3w": 2.5},
        ),
        economics=EconomicsParams(),
        engine=EngineParams(sim_start_s=0, sim_end_s=3600),
    )


def make_graph() -> nx.MultiDiGraph:
    G = nx.MultiDiGraph()
    G.graph["crs"] = "EPSG:32643"
    coords = {1: (0.0, 0.0), 2: (100.0, 0.0), 3: (100.0, 100.0), 4: (0.0, 100.0)}
    for nid, (x, y) in coords.items():
        G.add_node(nid, x=x, y=y)
    for u, v in [(1, 2), (2, 3), (3, 4), (4, 1)]:
        from shapely.geometry import LineString
        G.add_edge(
            u, v, key=0,
            highway="residential", length=100.0, speed_kmh=20.0,
            lanes_int=1, capacity_veh_h=400.0,
            geometry=LineString([coords[u], coords[v]]),
        )
    return G


def make_state(G: nx.MultiDiGraph, seed: int = 1) -> SimState:
    # Build edges
    edges = {}
    for u, v, k, data in G.edges(keys=True, data=True):
        length = float(data["length"])
        t0 = length / (float(data["speed_kmh"]) * 1000 / 3600)
        edges[(u, v, k)] = EdgeState(
            key=(u, v, k), length_m=length, speed_kmh=float(data["speed_kmh"]),
            lanes=int(data["lanes_int"]), c_base_veh_h=float(data["capacity_veh_h"]),
            highway=str(data["highway"]), t0_s=t0,
        )
    # Build bays — two legal bays on edge (1,2,0)
    bays = {
        "b1": BayState(
            bay_id="b1", edge_u=1, edge_v=2, edge_key=0, side="L",
            length_m=6.0, legal_flag=1,
            allowed_classes=["lcv", "goods3w"],
            centroid_x=50.0, centroid_y=1.5,
            price_per_hour=0.0, capacity_by_class={"lcv": 1, "goods3w": 1},
        ),
        "b2": BayState(
            bay_id="b2", edge_u=1, edge_v=2, edge_key=0, side="R",
            length_m=6.0, legal_flag=1,
            allowed_classes=["lcv", "goods3w"],
            centroid_x=50.0, centroid_y=-1.5,
            price_per_hour=0.0, capacity_by_class={"lcv": 1, "goods3w": 1},
        ),
    }
    coords = [
        ("b1", (1, 2, 0), 50.0, 1.5),
        ("b2", (1, 2, 0), 50.0, -1.5),
    ]
    return SimState(
        t_now=0.0, rng=np.random.default_rng(seed),
        edges=edges, bays=bays, vehicles={}, bay_coords=coords,
    )


def make_vehicles(n: int = 3) -> list[Vehicle]:
    out = []
    for i in range(n):
        out.append(Vehicle(
            id=i, cls="lcv" if i % 2 == 0 else "goods3w",
            origin_edge=(1, 2, 0), dest_edge=(1, 2, 0), dest_offset_m=50.0,
            scheduled_s=float(10 + i * 60), dwell_s=180.0, poi_id=f"poi_{i}",
        ))
    return out
