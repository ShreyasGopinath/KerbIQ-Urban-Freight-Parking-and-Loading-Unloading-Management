"""Event queue primitives for the discrete-event simulator.

Events are heap items `(time, seq, type, payload)`; `seq` is a monotonic
counter that breaks ties deterministically so the same seed and inputs
always replay the same schedule.
"""

from __future__ import annotations

import heapq
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any


class EventType(IntEnum):
    VEHICLE_DEPART = 0
    EDGE_ENTER = 1
    EDGE_EXIT = 2
    ARRIVE_DEST = 3
    PARK_START = 4
    PARK_END = 5
    SEARCH_RETRY = 6
    ENFORCEMENT_TICK = 7
    STATE_REFRESH = 8


@dataclass
class Event:
    t: float
    kind: EventType
    payload: dict[str, Any] = field(default_factory=dict)


class EventQueue:
    """Deterministic priority queue wrapping heapq."""

    def __init__(self) -> None:
        self._heap: list[tuple[float, int, int, dict[str, Any]]] = []
        self._seq = 0

    def push(self, t: float, kind: EventType, payload: dict[str, Any] | None = None) -> None:
        heapq.heappush(self._heap, (t, self._seq, int(kind), payload or {}))
        self._seq += 1

    def pop(self) -> Event | None:
        if not self._heap:
            return None
        t, _seq, kind, payload = heapq.heappop(self._heap)
        return Event(t=t, kind=EventType(kind), payload=payload)

    def __len__(self) -> int:
        return len(self._heap)

    def peek_time(self) -> float | None:
        return self._heap[0][0] if self._heap else None
