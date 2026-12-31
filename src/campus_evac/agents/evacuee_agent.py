"""One EvacueeAgent leads one student group: observe, plan, move, report."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from src.campus_evac.agents.base_agent import BaseAgent
from src.campus_evac.environment.campus_graph import CampusGraph
from src.campus_evac.planning.astar import RouteResult, find_route
from src.campus_evac.planning.csp_allocator import StudentGroup


class Status(Enum):
    WAITING = "waiting"  # has a route, not moved yet
    MOVING = "moving"
    ARRIVED = "arrived"
    STRANDED = "stranded"  # no usable exit right now; retried every step


@dataclass
class Observation:
    location: str
    open_paths: dict[str, float]
    blocked_paths: list[str]


class EvacueeAgent(BaseAgent):
    def __init__(self, group: StudentGroup) -> None:
        super().__init__(group.group_id)
        self.group = group
        self.location = group.building
        self.exit_id: str | None = None
        self.path: list[str] = []
        self.visited = [group.building]
        self.status = Status.STRANDED
        self.replans = 0

    def observe(self, campus: CampusGraph) -> Observation:
        open_paths, blocked = {}, []
        for neighbor in campus.G.neighbors(self.location):
            edge = campus.edge_data(self.location, neighbor)
            if edge["blocked"]:
                blocked.append(neighbor)
            else:
                open_paths[neighbor] = edge["congestion"] / edge["capacity"]
        return Observation(self.location, open_paths, blocked)

    def route_is_blocked(self, campus: CampusGraph) -> bool:
        return any(campus.is_blocked(u, v) for u, v in zip(self.path, self.path[1:]))

    def plan(self, campus: CampusGraph, exit_id: str) -> RouteResult:
        return find_route(campus, self.location, exit_id)

    def follow(self, exit_id: str, path: list[str]) -> None:
        self.exit_id, self.path = exit_id, list(path)
        if len(path) == 1:  # already standing at the assigned exit
            self.status = Status.ARRIVED
        else:
            self.status = Status.MOVING if len(self.visited) > 1 else Status.WAITING

    def strand(self) -> None:
        self.exit_id, self.path = None, []
        self.status = Status.STRANDED

    def move(self) -> None:
        """Walk one path segment."""
        self.path.pop(0)
        self.location = self.path[0]
        self.visited.append(self.location)
        self.status = Status.ARRIVED if self.location == self.exit_id else Status.MOVING

    @property
    def progress(self) -> float:
        """Share of the current route already walked (0 to 1).

        Arrived is 1. Stranded, or a route with nowhere left to walk, is 0:
        an empty path must not look like a finished evacuation.
        """
        if self.status is Status.ARRIVED:
            return 1.0
        if self.status is Status.STRANDED:
            return 0.0
        walked = len(self.visited) - 1
        remaining = max(len(self.path) - 1, 0)
        total = walked + remaining
        if total == 0 or remaining == 0:
            return 0.0
        return walked / total
