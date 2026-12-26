"""A* route planning on the campus graph.

A* is Dijkstra plus a *heuristic*: a cheap guess of the remaining cost.
We guess with straight-line distance on the map (x, y). Because walking
the streets is never shorter than a straight line (on this campus the
JSON distances are at least that long), the guess never overshoots the
true remaining cost. That property is called *admissible*, and it is why
A* still finds the cheapest path — usually after looking at fewer nodes
than Dijkstra.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from heapq import heappop, heappush

from src.campus_evac.environment.campus_graph import CampusGraph
from src.campus_evac.planning.costs import DEFAULT_WEIGHTS, CostWeights, edge_cost


@dataclass
class RouteResult:
    """What the planner returns to the caller."""

    found: bool
    path: list[str]
    cost: float
    start: str
    destination: str | None
    goals: tuple[str, ...]
    algorithm: str
    nodes_expanded: int
    message: str = ""
    # Optional extras for the report / comparison table
    extras: dict = field(default_factory=dict)

    def __bool__(self) -> bool:
        return self.found


def find_route(
    campus: CampusGraph,
    start: str,
    goals: str | Iterable[str] | None = None,
    *,
    weights: CostWeights = DEFAULT_WEIGHTS,
) -> RouteResult:
    """A* from *start* to one goal, or to the cheapest of several goals.

    If *goals* is omitted, every emergency **exit** on the campus is used.
    That is the usual evacuation question: "nearest usable exit from here?"
    """
    goal_list = _normalize_goals(campus, goals)
    return astar_search(campus, start, goal_list, weights=weights)


def astar_search(
    campus: CampusGraph,
    start: str,
    goals: Iterable[str],
    *,
    weights: CostWeights = DEFAULT_WEIGHTS,
) -> RouteResult:
    """Run A* with a straight-line heuristic (see module docstring)."""
    goal_set = tuple(_normalize_goals(campus, goals))
    heuristic = _euclidean_heuristic(campus, goal_set, weights)
    return _best_first_search(
        campus,
        start,
        goal_set,
        heuristic=heuristic,
        algorithm="astar",
        weights=weights,
    )


def _normalize_goals(
    campus: CampusGraph, goals: str | Iterable[str] | None
) -> list[str]:
    if goals is None:
        goal_list = list(campus.exits())
    elif isinstance(goals, str):
        goal_list = [goals]
    else:
        goal_list = list(goals)

    if not goal_list:
        raise ValueError("At least one destination is required")

    unknown = [node for node in goal_list if node not in campus.G]
    if unknown:
        raise ValueError(f"Unknown destination(s): {unknown}")
    return goal_list


def _euclidean_heuristic(
    campus: CampusGraph,
    goals: tuple[str, ...],
    weights: CostWeights,
) -> Callable[[str], float]:
    """h(n) = distance_weight × straight-line metres to the closest goal.

    Time and congestion are left out of h() on purpose. The real edge cost
    is always at least ``distance_weight * distance``, and street distance
    on this map is at least the straight-line length, so h() never
    overestimates. That keeps A* optimal (admissible heuristic).
    """
    pos = campus.positions()
    scale = weights.distance

    def h(node: str) -> float:
        x, y = pos[node]
        best = math.inf
        for goal in goals:
            gx, gy = pos[goal]
            metres = math.hypot(x - gx, y - gy)
            guess = scale * metres
            best = min(best, guess)
        return 0.0 if math.isinf(best) else best

    return h


def _best_first_search(
    campus: CampusGraph,
    start: str,
    goals: tuple[str, ...],
    *,
    heuristic: Callable[[str], float],
    algorithm: str,
    weights: CostWeights,
) -> RouteResult:
    """Shared loop for A* (h > 0) and Dijkstra (h = 0)."""
    if start not in campus.G:
        raise ValueError(f"Unknown start node: {start!r}")

    walkable = campus.walkable_graph()
    goal_set = set(goals)

    if start in goal_set:
        return RouteResult(
            found=True,
            path=[start],
            cost=0.0,
            start=start,
            destination=start,
            goals=goals,
            algorithm=algorithm,
            nodes_expanded=0,
            message="Already at the destination.",
        )

    # (f_score, tie_breaker, node) — tie_breaker keeps heap comparisons stable.
    open_heap: list[tuple[float, int, str]] = []
    tie = 0
    g_score: dict[str, float] = {start: 0.0}
    came_from: dict[str, str] = {}
    closed: set[str] = set()
    expanded = 0

    heappush(open_heap, (heuristic(start), tie, start))

    while open_heap:
        _f, _t, current = heappop(open_heap)
        if current in closed:
            continue
        closed.add(current)
        expanded += 1

        if current in goal_set:
            path = _reconstruct(came_from, current)
            return RouteResult(
                found=True,
                path=path,
                cost=round(g_score[current], 4),
                start=start,
                destination=current,
                goals=goals,
                algorithm=algorithm,
                nodes_expanded=expanded,
            )

        if current not in walkable:
            continue

        for neighbor in walkable.neighbors(current):
            attrs = walkable.edges[current, neighbor]
            tentative = g_score[current] + edge_cost(attrs, weights)
            if tentative >= g_score.get(neighbor, math.inf):
                continue
            # Better path found: reopen even if we expanded this node earlier.
            closed.discard(neighbor)
            came_from[neighbor] = current
            g_score[neighbor] = tentative
            tie += 1
            f_score = tentative + heuristic(neighbor)
            heappush(open_heap, (f_score, tie, neighbor))

    return RouteResult(
        found=False,
        path=[],
        cost=math.inf,
        start=start,
        destination=None,
        goals=goals,
        algorithm=algorithm,
        nodes_expanded=expanded,
        message=(
            f"No walkable route from {start!r} to {list(goals)!r}. "
            "All connecting paths may be blocked."
        ),
    )


def _reconstruct(came_from: dict[str, str], current: str) -> list[str]:
    path = [current]
    while current in came_from:
        current = came_from[current]
        path.append(current)
    path.reverse()
    return path
