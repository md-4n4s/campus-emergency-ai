"""Module 3: assign student groups to emergency exits with OR-Tools CP-SAT.

A* (Module 2) finds the route and cost for every (group, exit) pair.
CP-SAT then chooses which exit each group uses.

Exit capacity = students the exit can take in one evacuation wave.
Use ``waves`` to allow several waves through each exit.
A group is never split between exits.
"""

from __future__ import annotations

from dataclasses import dataclass

from ortools.sat.python import cp_model

from src.campus_evac.environment.campus_graph import CampusGraph, load_campus
from src.campus_evac.planning.astar import RouteResult, find_route

COST_SCALE = 10_000  # CP-SAT needs whole numbers


@dataclass(frozen=True)
class StudentGroup:
    group_id: str
    building: str
    size: int


@dataclass(frozen=True)
class Assignment:
    group: StudentGroup
    exit_id: str
    route: list[str]
    route_cost: float


@dataclass
class AllocationReport:
    assignments: list[Assignment]
    unassigned: list[tuple[StudentGroup, str]]  # (group, reason)
    exit_load: dict[str, int]
    exit_capacity: dict[str, int]

    @property
    def complete(self) -> bool:
        return not self.unassigned

    @property
    def total_cost(self) -> float:
        """Sum of group size x route cost, for assigned groups only."""
        return round(sum(a.group.size * a.route_cost for a in self.assignments), 2)

    def to_text(self) -> str:
        lines = ["EXIT ALLOCATION REPORT", "=" * 22]
        for a in self.assignments:
            lines.append(
                f"{a.group.group_id}: {a.group.size} students, "
                f"{a.group.building} -> {a.exit_id} (cost {a.route_cost:.1f})"
            )
            lines.append(f"    route: {' > '.join(a.route)}")
        if self.unassigned:
            lines.append("\nNOT ASSIGNED")
            for group, reason in self.unassigned:
                lines.append(f"{group.group_id}: {group.size} students - {reason}")
        lines.append("\nEXIT LOAD")
        for exit_id, capacity in self.exit_capacity.items():
            lines.append(f"{exit_id}: {self.exit_load[exit_id]}/{capacity}")
        assigned = sum(a.group.size for a in self.assignments)
        waiting = sum(g.size for g, _ in self.unassigned)
        lines.append(f"\nAssigned: {assigned}  Not assigned: {waiting}")
        lines.append(f"Total cost (students x route cost): {self.total_cost}")
        return "\n".join(lines)


def allocate_exits(
    campus: CampusGraph, groups: list[StudentGroup], *, waves: int = 1
) -> AllocationReport:
    """Place as many students as possible, then minimize total route cost."""
    _validate(campus, groups, waves)
    capacity = {e: int(campus.G.nodes[e]["capacity"]) * waves for e in campus.exits()}

    # A* for every pair. Blocked paths are ignored by find_route.
    routes: dict[tuple[int, str], RouteResult] = {}
    for i, group in enumerate(groups):
        for exit_id in capacity:
            result = find_route(campus, group.building, exit_id)
            if result.found:
                routes[i, exit_id] = result

    model = cp_model.CpModel()
    x = {(i, e): model.new_bool_var(f"x_{i}_{e}") for i, e in routes}

    for i in range(len(groups)):
        model.add(sum(var for (g, _), var in x.items() if g == i) <= 1)
    for exit_id, limit in capacity.items():
        model.add(
            sum(groups[i].size * var for (i, e), var in x.items() if e == exit_id)
            <= limit
        )

    placed = sum(groups[i].size * var for (i, _), var in x.items())
    cost = sum(
        groups[i].size * round(routes[i, e].cost * COST_SCALE) * var
        for (i, e), var in x.items()
    )

    solver = cp_model.CpSolver()
    solver.parameters.num_workers = 1  # same answer on every run
    solver.parameters.max_time_in_seconds = 20

    model.maximize(placed)
    _solve(solver, model)
    model.add(placed == int(solver.objective_value))
    model.minimize(cost)
    _solve(solver, model)

    assignments: list[Assignment] = []
    unassigned: list[tuple[StudentGroup, str]] = []
    load = {e: 0 for e in capacity}
    for i, group in enumerate(groups):
        chosen = next(
            (e for (g, e), v in x.items() if g == i and solver.value(v)), None
        )
        if chosen is not None:
            route = routes[i, chosen]
            assignments.append(Assignment(group, chosen, route.path, route.cost))
            load[chosen] += group.size
            continue
        reachable = [e for (g, e) in routes if g == i]
        if not reachable:
            reason = "no open route to any exit"
        elif group.size > max(capacity[e] for e in reachable):
            reason = "group is larger than every reachable exit; split it"
        else:
            reason = "not enough exit capacity"
        unassigned.append((group, reason))

    return AllocationReport(assignments, unassigned, load, capacity)


def _solve(solver: cp_model.CpSolver, model: cp_model.CpModel) -> None:
    status = solver.solve(model)
    if status not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError(f"Solver failed: {solver.status_name(status)}")


def _validate(campus: CampusGraph, groups: list[StudentGroup], waves: int) -> None:
    if waves < 1:
        raise ValueError("waves must be at least 1")
    ids = [g.group_id for g in groups]
    if len(ids) != len(set(ids)):
        raise ValueError("group_id values must be unique")
    for group in groups:
        if group.building not in campus.buildings():
            raise ValueError(f"Unknown building: {group.building!r}")
        if group.size <= 0:
            raise ValueError("group size must be positive")


SAMPLE_GROUPS = [
    StudentGroup("G1", "LIB", 12),
    StudentGroup("G2", "HST", 10),
    StudentGroup("G3", "CS", 10),
    StudentGroup("G4", "ENG", 9),
    StudentGroup("G5", "SPT", 8),
    StudentGroup("G6", "CAF", 5),
    StudentGroup("G7", "AUD", 10),
    StudentGroup("G8", "ADM", 10),
    StudentGroup("G9", "LAB", 8),
]


if __name__ == "__main__":
    print(allocate_exits(load_campus(), SAMPLE_GROUPS, waves=2).to_text())
