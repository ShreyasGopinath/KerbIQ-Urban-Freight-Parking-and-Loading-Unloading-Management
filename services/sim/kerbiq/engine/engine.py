"""Event-driven mesoscopic simulation orchestrator.

Processes events from the priority queue in time order, mutating `SimState`
and the policy's view of the world. Vehicle flow follows the state machine
in `vehicle.VehicleState`.
"""

from __future__ import annotations

from typing import Any

import networkx as nx

from kerbiq.config import SimParams
from kerbiq.engine.choice import choose
from kerbiq.engine.congestion import (
    add_blockage,
    bpr_travel_time,
    remove_blockage,
    update_ema_flow,
)
from kerbiq.engine.edge_speeds import EdgeSpeedRecorder
from kerbiq.engine.enforcement import EnforcementModel
from kerbiq.engine.events import Event, EventQueue, EventType
from kerbiq.engine.routing import RoutingCache, shortest_path
from kerbiq.engine.state import SimState, TrajectoryEntry
from kerbiq.engine.vehicle import EdgeKey, Vehicle, VehicleState
from kerbiq.policies.base import Policy


class Simulation:
    def __init__(
        self,
        G: nx.MultiDiGraph,
        state: SimState,
        params: SimParams,
        policy: Policy,
        enforcement: EnforcementModel | None = None,
        record_edge_speeds: bool = True,
    ) -> None:
        self.G = G
        self.state = state
        self.p = params
        self.policy = policy
        self.enforcement = enforcement or EnforcementModel(params.enforcement)
        self.pq = EventQueue()
        self.routing = RoutingCache(bucket_s=params.engine.routing_cache_bucket_s)
        # Read-only observer: per-edge speed ratios for replay (no RNG, no events).
        self.edge_speeds: EdgeSpeedRecorder | None = (
            EdgeSpeedRecorder(state.edges, params) if record_edge_speeds else None
        )

    # ── scheduling ─────────────────────────────────────────────────────────
    def seed_initial_events(self) -> None:
        self.policy.preprocess_vehicles(self.state, self.p)
        self.enforcement.init_units(self.G, self.state)

        eng = self.p.engine
        t0, t1 = float(eng.sim_start_s), float(eng.sim_end_s)
        # Vehicle departs when scheduled (clipped into window)
        for v in self.state.vehicles.values():
            dep_t = max(v.scheduled_s, t0)
            if dep_t >= t1:
                continue
            self.pq.push(dep_t, EventType.VEHICLE_DEPART, {"vid": v.id})
        # Periodic refresh
        t = t0
        while t < t1:
            self.pq.push(t, EventType.STATE_REFRESH, {})
            t += eng.state_refresh_s
        # Periodic per-edge enforcement
        t = t0
        while t < t1:
            self.pq.push(t, EventType.ENFORCEMENT_TICK, {})
            t += eng.enforcement_tick_s

    # ── main loop ──────────────────────────────────────────────────────────
    def run(self) -> None:
        self.seed_initial_events()
        t_end = float(self.p.engine.sim_end_s)
        while True:
            ev = self.pq.pop()
            if ev is None or ev.t > t_end:
                break
            if self.edge_speeds is not None:
                self.edge_speeds.advance_to(ev.t)
            self.state.t_now = ev.t
            self._dispatch(ev)
        if self.edge_speeds is not None:
            self.edge_speeds.finish()

    # ── dispatch ───────────────────────────────────────────────────────────
    def _dispatch(self, ev: Event) -> None:
        kind = ev.kind
        if kind == EventType.VEHICLE_DEPART:
            self._on_depart(ev)
        elif kind == EventType.EDGE_ENTER:
            self._on_edge_enter(ev)
        elif kind == EventType.EDGE_EXIT:
            self._on_edge_exit(ev)
        elif kind == EventType.ARRIVE_DEST:
            self._on_arrive_dest(ev)
        elif kind == EventType.PARK_START:
            self._on_park_start(ev)
        elif kind == EventType.PARK_END:
            self._on_park_end(ev)
        elif kind == EventType.SEARCH_RETRY:
            self._on_search_retry(ev)
        elif kind == EventType.ENFORCEMENT_TICK:
            self._on_enforcement_tick(ev)
        elif kind == EventType.STATE_REFRESH:
            self._on_state_refresh(ev)

    # ── logging helpers ────────────────────────────────────────────────────
    def _log(self, ev_kind: EventType, vehicle: Vehicle | None = None, **extra: Any) -> None:
        row: dict[str, Any] = {
            "t": self.state.t_now,
            "event": int(ev_kind),
            "vehicle_id": vehicle.id if vehicle else -1,
        }
        row.update(extra)
        self.state.event_log.append(row)

    def _traj(self, v: Vehicle, x: float, y: float) -> None:
        if v.id not in self.state.trajectory_log:
            self.state.trajectory_log[v.id] = TrajectoryEntry(cls=v.cls, poi_id=v.poi_id)
        self.state.trajectory_log[v.id].points.append(
            (self.state.t_now, x, y, int(v.state))
        )

    def _edge_point(self, ek: EdgeKey, offset_m: float) -> tuple[float, float]:
        """Return (x, y) in projected CRS for a point along an edge."""
        u = self.G.nodes[ek[0]]
        v = self.G.nodes[ek[1]]
        ux, uy = float(u["x"]), float(u["y"])
        vx, vy = float(v["x"]), float(v["y"])
        edge = self.state.edges.get(ek)
        length = edge.length_m if edge else 1.0
        frac = min(max(offset_m / max(length, 0.1), 0.0), 1.0)
        return ux + frac * (vx - ux), uy + frac * (vy - uy)

    # ── handlers ───────────────────────────────────────────────────────────
    def _on_depart(self, ev: Event) -> None:
        v = self.state.vehicles[ev.payload["vid"]]
        v.state = VehicleState.EN_ROUTE
        v.depart_s = self.state.t_now
        # Compute initial path from origin -> dest (node u of dest edge)
        dst_node = v.dest_edge[0]
        src_node = v.origin_edge[0]
        v.path = shortest_path(
            self.G, self.state, self.p.congestion, src_node, dst_node,
            self.state.t_now, self.routing,
        )
        # Ensure the destination edge is on the path (append if not)
        if not v.path or v.path[-1] != v.dest_edge:
            v.path.append(v.dest_edge)
        v.path_idx = 0
        self._log(EventType.VEHICLE_DEPART, v)
        self._schedule_edge_traversal(v)

    def _schedule_edge_traversal(self, v: Vehicle) -> None:
        if v.path_idx >= len(v.path):
            # Nothing to traverse — vehicle already at destination
            self.pq.push(self.state.t_now, EventType.ARRIVE_DEST, {"vid": v.id})
            return
        ek = v.path[v.path_idx]
        edge = self.state.edges.get(ek)
        if edge is None:
            # Edge missing from graph — treat as arrived
            self.pq.push(self.state.t_now, EventType.ARRIVE_DEST, {"vid": v.id})
            return
        self.pq.push(self.state.t_now, EventType.EDGE_ENTER, {"vid": v.id, "ek": ek})

    def _on_edge_enter(self, ev: Event) -> None:
        v = self.state.vehicles[ev.payload["vid"]]
        ek: EdgeKey = ev.payload["ek"]
        edge = self.state.edges[ek]
        t_travel = bpr_travel_time(edge, self.state.t_now, self.p.congestion)
        self.pq.push(
            self.state.t_now + t_travel,
            EventType.EDGE_EXIT,
            {"vid": v.id, "ek": ek},
        )
        x, y = self._edge_point(ek, 0.0)
        self._traj(v, x, y)

    def _on_edge_exit(self, ev: Event) -> None:
        v = self.state.vehicles[ev.payload["vid"]]
        ek: EdgeKey = ev.payload["ek"]
        edge = self.state.edges[ek]
        update_ema_flow(edge, self.state.t_now, self.p.engine.ema_tau_s)
        v.distance_m += edge.length_m
        v.path_idx += 1
        # If we just exited the destination edge, arrive
        if ek == v.dest_edge:
            self.pq.push(self.state.t_now, EventType.ARRIVE_DEST, {"vid": v.id})
            return
        # If path went stale (refresh triggered), reroute
        if v.path_stale:
            v.path_stale = False
            cur_node = ek[1]
            dst_node = v.dest_edge[0]
            new_path = shortest_path(
                self.G, self.state, self.p.congestion, cur_node, dst_node,
                self.state.t_now, self.routing,
            )
            v.path = v.path[: v.path_idx] + new_path
            if not v.path or v.path[-1] != v.dest_edge:
                v.path.append(v.dest_edge)
        self._schedule_edge_traversal(v)

    def _on_arrive_dest(self, ev: Event) -> None:
        v = self.state.vehicles[ev.payload["vid"]]
        v.state = VehicleState.SEARCHING
        v.arrive_dest_s = self.state.t_now
        dx, dy = self._edge_point(v.dest_edge, v.dest_offset_m)
        self._traj(v, dx, dy)

        reserved_bay_id = self.policy.on_arrive_dest(v, dx, dy, self.state, self.p)
        if reserved_bay_id is not None:
            v.chosen_option = "legal"
            v.choice_reason = "reservation"
            self.pq.push(
                self.state.t_now, EventType.PARK_START,
                {"vid": v.id, "bay_id": reserved_bay_id, "mode": "legal"},
            )
            return

        alt, _probs = choose(
            v, dx, dy, self.state,
            self.p.choice, self.p.enforcement,
            self.p.congestion.double_park_blockage_factor.get(v.cls, 0.3),
            self.policy.admission, self.policy.price,
        )
        v.chosen_option = alt.kind

        if alt.kind == "legal" and alt.bay is not None:
            self.pq.push(
                self.state.t_now, EventType.PARK_START,
                {"vid": v.id, "bay_id": alt.bay.bay_id, "mode": "legal"},
            )
        elif alt.kind == "cruise":
            retry_delay = max(v.dwell_s * 0.0, 30.0)  # fixed 30 s cruise loop
            cruise_dist = self.p.choice.cruise_speed_kmh * 1000.0 / 3600.0 * retry_delay
            v.search_distance_m += cruise_dist
            v.distance_m += cruise_dist
            v.wait_s += retry_delay  # accumulate search/cruising time
            if v.search_retries >= self.p.choice.max_search_retries:
                # Fall back to double-park
                self.pq.push(
                    self.state.t_now, EventType.PARK_START,
                    {"vid": v.id, "bay_id": None, "mode": "double"},
                )
            else:
                v.search_retries += 1
                self.pq.push(
                    self.state.t_now + retry_delay,
                    EventType.SEARCH_RETRY, {"vid": v.id},
                )
        elif alt.kind == "double":
            self.pq.push(
                self.state.t_now, EventType.PARK_START,
                {"vid": v.id, "bay_id": None, "mode": "double"},
            )
        else:  # footpath
            self.pq.push(
                self.state.t_now, EventType.PARK_START,
                {"vid": v.id, "bay_id": None, "mode": "footpath"},
            )

    def _on_search_retry(self, ev: Event) -> None:
        # Re-run parking choice
        self.pq.push(self.state.t_now, EventType.ARRIVE_DEST, {"vid": ev.payload["vid"]})

    def _on_park_start(self, ev: Event) -> None:
        v = self.state.vehicles[ev.payload["vid"]]
        mode = ev.payload["mode"]
        v.park_start_s = self.state.t_now
        v.park_seq += 1
        seq = v.park_seq
        if mode == "legal":
            bay_id = ev.payload["bay_id"]
            bay = self.state.bays[bay_id]
            bay.occupants.append(v.id)
            v.state = VehicleState.PARKED_LEGAL
            v.chosen_bay_id = bay_id
            v.price_paid_per_hr = bay.price_per_hour
        elif mode == "double":
            v.state = VehicleState.PARKED_DOUBLE
            factor = self.p.congestion.double_park_blockage_factor.get(v.cls, 0.3)
            add_blockage(self.state.edges[v.dest_edge], factor)
        else:
            v.state = VehicleState.PARKED_FOOTPATH
        self._log(
            EventType.PARK_START, v, mode=mode, bay_id=ev.payload.get("bay_id"),
            price=v.price_paid_per_hr if mode == "legal" else None,
        )
        self.pq.push(
            self.state.t_now + v.dwell_s, EventType.PARK_END,
            {"vid": v.id, "mode": mode, "bay_id": ev.payload.get("bay_id"), "park_seq": seq},
        )

    def _on_park_end(self, ev: Event) -> None:
        v = self.state.vehicles[ev.payload["vid"]]
        if ev.payload.get("park_seq", v.park_seq) != v.park_seq or v.state == VehicleState.DEPARTED:
            return
        mode = ev.payload["mode"]
        v.park_end_s = self.state.t_now
        actual_dwell = max(v.park_end_s - v.park_start_s, 0.0)
        if mode == "legal":
            bay = self.state.bays[ev.payload["bay_id"]]
            if v.id in bay.occupants:
                bay.occupants.remove(v.id)
            bay.occupied_veh_seconds += actual_dwell
        elif mode == "double":
            factor = self.p.congestion.double_park_blockage_factor.get(v.cls, 0.3)
            remove_blockage(self.state.edges[v.dest_edge], factor)
        v.state = VehicleState.DEPARTED
        v.idle_s += actual_dwell
        self._log(EventType.PARK_END, v, mode=mode, bay_id=ev.payload.get("bay_id"))

    def _on_enforcement_tick(self, ev: Event) -> None:  # noqa: ARG002
        self.enforcement.step(
            self.state.t_now,
            float(self.p.engine.enforcement_tick_s),
            self.G,
            self.state,
            self.pq,
        )

    def _on_state_refresh(self, ev: Event) -> None:  # noqa: ARG002
        # Mark active en-route vehicles' paths as stale (will reroute on next exit)
        for v in self.state.vehicles.values():
            if v.state == VehicleState.EN_ROUTE:
                v.path_stale = True
        self.policy.on_tick(self.state)
