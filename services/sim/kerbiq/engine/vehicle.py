"""Vehicle state tracked through its lifecycle."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import IntEnum


class VehicleState(IntEnum):
    SCHEDULED = 0
    EN_ROUTE = 1
    SEARCHING = 2
    PARKED_LEGAL = 3
    PARKED_DOUBLE = 4
    PARKED_FOOTPATH = 5
    DEPARTED = 6


EdgeKey = tuple[int, int, int]


@dataclass
class Vehicle:
    id: int
    cls: str
    origin_edge: EdgeKey
    dest_edge: EdgeKey
    dest_offset_m: float
    scheduled_s: float      # when the vehicle is dispatched
    dwell_s: float          # delivery dwell duration
    poi_id: str

    path: list[EdgeKey] = field(default_factory=list)
    path_idx: int = 0
    state: VehicleState = VehicleState.SCHEDULED
    path_stale: bool = False

    # Running tallies
    distance_m: float = 0.0
    idle_s: float = 0.0
    wait_s: float = 0.0
    search_distance_m: float = 0.0
    search_retries: int = 0
    fine_inr: float = 0.0
    overstay_penalty_inr: float = 0.0
    hub_cost_inr: float = 0.0
    park_seq: int = 0  # increments on PARK_START to ignore stale PARK_END after forced depart

    # Timestamps
    depart_s: float = 0.0
    arrive_dest_s: float = 0.0
    park_start_s: float = 0.0
    park_end_s: float = 0.0

    # Outcome
    chosen_option: str = ""        # "legal" | "double" | "footpath" | "cruise"
    chosen_bay_id: str | None = None
    # Bay price (INR/h) in force when the vehicle started its legal stop.
    price_paid_per_hr: float = 0.0
    reserved_bay_id: str | None = None
    choice_reason: str = ""
