"""Patrol-based kerb enforcement model.

Simulates enforcement patrol units traversing configured routes and shift
schedules, detecting double-parked and footpath-parked vehicles within a
detection radius, issuing fines with hour-dependent probabilities, and
optionally forcing immediate departure after a citation.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import networkx as nx
import numpy as np
from pydantic import BaseModel, Field

from kerbiq.config import EnforcementParams
from kerbiq.engine.events import EventQueue, EventType
from kerbiq.engine.state import SimState
from kerbiq.engine.vehicle import EdgeKey, Vehicle, VehicleState


class PatrolUnitSpec(BaseModel):
    """Optional explicit patrol unit specification in a scenario file."""

    unit_id: str = "patrol_0"
    route_edges: list[tuple[int, int, int]] = Field(default_factory=list)
    shift_start_s: float = Field(default=25200.0, ge=0.0, le=86400.0)
    shift_end_s: float = Field(default=64800.0, ge=0.0, le=86400.0)
    speed_kmh: float | None = Field(default=None, gt=0.0, le=80.0)
    detection_radius_m: float | None = Field(default=None, gt=0.0, le=2000.0)


class EnforcementOverride(BaseModel):
    """Scenario-level enforcement configuration validated by Pydantic."""

    intensity_scale: float = Field(default=1.0, ge=0.0, le=20.0)
    fine_amount_inr: float | None = Field(default=None, ge=0.0)
    force_depart_on_fine: bool | None = None
    detection_radius_m: float | None = Field(default=None, gt=0.0, le=2000.0)
    patrol_speed_kmh: float | None = Field(default=None, gt=0.0, le=80.0)
    n_patrol_units: int = Field(default=0, ge=0, le=20)
    shift_start_s: float = Field(default=25200.0, ge=0.0, le=86400.0)
    shift_end_s: float = Field(default=64800.0, ge=0.0, le=86400.0)
    fine_prob_by_hour: dict[int, float] = Field(default_factory=dict)
    patrol_units: list[PatrolUnitSpec] = Field(default_factory=list)


@dataclass
class PatrolUnit:
    """Runtime state of a single mobile enforcement patrol unit."""

    unit_id: str
    route_edges: list[EdgeKey]
    shift_start_s: float
    shift_end_s: float
    speed_m_s: float
    detection_radius_m: float
    route_idx: int = 0
    offset_m: float = 0.0
    x: float = 0.0
    y: float = 0.0

    def is_active(self, t_now: float) -> bool:
        return self.shift_start_s <= t_now <= self.shift_end_s and bool(self.route_edges)

    def advance(self, dt_s: float, G: nx.MultiDiGraph, state: SimState) -> None:
        """Advance the patrol unit along its cyclic edge route."""
        if not self.route_edges:
            return
        dist_left = self.speed_m_s * dt_s
        steps = 0
        while dist_left > 0.0 and steps < len(self.route_edges) + 2:
            ek = self.route_edges[self.route_idx]
            edge = state.edges.get(ek)
            length = edge.length_m if edge is not None else 50.0
            rem = max(length - self.offset_m, 0.0)
            if dist_left < rem:
                self.offset_m += dist_left
                dist_left = 0.0
            else:
                dist_left -= rem
                self.offset_m = 0.0
                self.route_idx = (self.route_idx + 1) % len(self.route_edges)
            steps += 1
        ek = self.route_edges[self.route_idx]
        self.x, self.y = _edge_xy(G, state, ek, self.offset_m)


def _edge_xy(
    G: nx.MultiDiGraph,
    state: SimState,
    ek: EdgeKey,
    offset_m: float,
) -> tuple[float, float]:
    if ek[0] not in G.nodes or ek[1] not in G.nodes:
        return 0.0, 0.0
    u = G.nodes[ek[0]]
    v = G.nodes[ek[1]]
    ux, uy = float(u.get("x", 0.0)), float(u.get("y", 0.0))
    vx, vy = float(v.get("x", 0.0)), float(v.get("y", 0.0))
    edge = state.edges.get(ek)
    length = edge.length_m if edge is not None else 1.0
    frac = min(max(offset_m / max(length, 0.1), 0.0), 1.0)
    return ux + frac * (vx - ux), uy + frac * (vy - uy)


def _default_corridor_route(G: nx.MultiDiGraph, state: SimState) -> list[EdgeKey]:
    """Build a deterministic patrol loop covering high-demand or central edges."""
    if not state.edges:
        return []
    demand_counts: dict[EdgeKey, int] = {}
    for v in state.vehicles.values():
        demand_counts[v.dest_edge] = demand_counts.get(v.dest_edge, 0) + 1
    ranked = sorted(
        state.edges.keys(),
        key=lambda ek: (-demand_counts.get(ek, 0), ek),
    )
    return ranked[: min(20, len(ranked))]


class EnforcementModel:
    """Evaluates patrol detection and issues fines on ENFORCEMENT_TICK."""

    def __init__(
        self,
        base_params: EnforcementParams,
        override: EnforcementOverride | None = None,
    ) -> None:
        ov = override or EnforcementOverride()
        self.base_prob_per_min = base_params.fine_probability_per_min
        self.intensity_scale = ov.intensity_scale
        self.fine_amount_inr = (
            ov.fine_amount_inr if ov.fine_amount_inr is not None else base_params.fine_amount_inr
        )
        self.force_depart_on_fine = (
            ov.force_depart_on_fine
            if ov.force_depart_on_fine is not None
            else base_params.force_depart_on_fine
        )
        self.detection_radius_m = (
            ov.detection_radius_m
            if ov.detection_radius_m is not None
            else base_params.detection_radius_m
        )
        patrol_kmh = (
            ov.patrol_speed_kmh if ov.patrol_speed_kmh is not None else base_params.patrol_speed_kmh
        )
        self.patrol_speed_m_s = patrol_kmh * 1000.0 / 3600.0
        self.fine_prob_by_hour = dict(ov.fine_prob_by_hour)
        self._override = ov
        self.units: list[PatrolUnit] = []

    def init_units(self, G: nx.MultiDiGraph, state: SimState) -> None:
        """Initialise patrol units from explicit specs or default corridor route."""
        self.units.clear()
        default_route = _default_corridor_route(G, state)
        if self._override.patrol_units:
            for spec in self._override.patrol_units:
                route: list[EdgeKey] = (
                    [(int(e[0]), int(e[1]), int(e[2])) for e in spec.route_edges]
                    or list(default_route)
                )
                spd = (
                    spec.speed_kmh * 1000.0 / 3600.0
                    if spec.speed_kmh is not None
                    else self.patrol_speed_m_s
                )
                rad = (
                    spec.detection_radius_m
                    if spec.detection_radius_m is not None
                    else self.detection_radius_m
                )
                x0, y0 = _edge_xy(G, state, route[0], 0.0) if route else (0.0, 0.0)
                self.units.append(
                    PatrolUnit(
                        unit_id=spec.unit_id,
                        route_edges=route,
                        shift_start_s=spec.shift_start_s,
                        shift_end_s=spec.shift_end_s,
                        speed_m_s=spd,
                        detection_radius_m=rad,
                        x=x0,
                        y=y0,
                    )
                )
        elif self._override.n_patrol_units > 0 and default_route:
            n = self._override.n_patrol_units
            for i in range(n):
                start_idx = (i * len(default_route)) // n
                x0, y0 = _edge_xy(G, state, default_route[start_idx], 0.0)
                self.units.append(
                    PatrolUnit(
                        unit_id=f"patrol_{i}",
                        route_edges=list(default_route),
                        shift_start_s=self._override.shift_start_s,
                        shift_end_s=self._override.shift_end_s,
                        speed_m_s=self.patrol_speed_m_s,
                        detection_radius_m=self.detection_radius_m,
                        route_idx=start_idx,
                        x=x0,
                        y=y0,
                    )
                )

    def prob_per_min(self, t_now: float) -> float:
        hour = int(t_now // 3600)
        base = self.fine_prob_by_hour.get(hour, self.base_prob_per_min)
        return max(0.0, base * self.intensity_scale)

    def _within_patrol_radius(
        self,
        v: Vehicle,
        G: nx.MultiDiGraph,
        state: SimState,
        active_units: list[PatrolUnit],
    ) -> bool:
        vx, vy = _edge_xy(G, state, v.dest_edge, v.dest_offset_m)
        for u in active_units:
            if math.hypot(vx - u.x, vy - u.y) <= u.detection_radius_m:
                return True
        return False

    def step(
        self,
        t_now: float,
        tick_s: float,
        G: nx.MultiDiGraph,
        state: SimState,
        pq: EventQueue,
    ) -> list[dict[str, Any]]:
        """Advance patrols and evaluate fines for illegally parked vehicles."""
        for u in self.units:
            if u.is_active(t_now):
                u.advance(tick_s, G, state)

        active_units = [u for u in self.units if u.is_active(t_now)]
        use_patrol_filter = len(self.units) > 0
        if use_patrol_filter and not active_units:
            return []

        rate = self.prob_per_min(t_now)
        if rate <= 0.0:
            return []

        tick_min = tick_s / 60.0
        p = 1.0 - float(np.exp(-rate * tick_min))
        fined_events: list[dict[str, Any]] = []

        for v in state.vehicles.values():
            if v.state not in (VehicleState.PARKED_DOUBLE, VehicleState.PARKED_FOOTPATH):
                continue
            if use_patrol_filter and not self._within_patrol_radius(v, G, state, active_units):
                continue
            if state.rng.random() < p:
                v.fine_inr += self.fine_amount_inr
                ev_info: dict[str, Any] = {
                    "vehicle_id": v.id,
                    "fine": self.fine_amount_inr,
                    "forced_depart": self.force_depart_on_fine,
                }
                fined_events.append(ev_info)
                state.event_log.append({
                    "t": t_now,
                    "event": int(EventType.ENFORCEMENT_TICK),
                    "vehicle_id": v.id,
                    "fine": self.fine_amount_inr,
                })
                if self.force_depart_on_fine:
                    mode = "double" if v.state == VehicleState.PARKED_DOUBLE else "footpath"
                    pq.push(
                        t_now,
                        EventType.PARK_END,
                        {"vid": v.id, "mode": mode, "bay_id": None, "park_seq": v.park_seq},
                    )
        return fined_events
