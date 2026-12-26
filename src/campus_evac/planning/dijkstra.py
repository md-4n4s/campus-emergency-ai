"""Dijkstra's algorithm — the baseline next to A*.

Same edge costs as A*, but the heuristic is always 0. That means Dijkstra
expands nodes in order of *true cost so far* only. It still finds the cheapest
path; it usually visits more nodes than A* because it has no "sense of
direction" toward the exit.
"""

from __future__ import annotations

from collections.abc import Iterable

from src.campus_evac.environment.campus_graph import CampusGraph
from src.campus_evac.planning.astar import (
    RouteResult,
    _best_first_search,
    _normalize_goals,
)
from src.campus_evac.planning.costs import DEFAULT_WEIGHTS, CostWeights


def dijkstra_search(
    campus: CampusGraph,
    start: str,
    goals: str | Iterable[str] | None = None,
    *,
    weights: CostWeights = DEFAULT_WEIGHTS,
) -> RouteResult:
    """Cheapest path from *start* to any node in *goals* (exits if omitted)."""
    goal_list = tuple(_normalize_goals(campus, goals))
    return _best_first_search(
        campus,
        start,
        goal_list,
        heuristic=lambda _node: 0.0,
        algorithm="dijkstra",
        weights=weights,
    )


def compare_planners(
    campus: CampusGraph,
    start: str,
    goals: str | Iterable[str] | None = None,
    *,
    weights: CostWeights = DEFAULT_WEIGHTS,
) -> dict:
    """Run A* and Dijkstra on the same query. Used by tests and the CLI."""
    from src.campus_evac.planning.astar import astar_search

    goal_list = _normalize_goals(campus, goals)
    astar_result = astar_search(campus, start, goal_list, weights=weights)
    dijkstra_result = dijkstra_search(campus, start, goal_list, weights=weights)
    return {
        "start": start,
        "goals": goal_list,
        "astar": astar_result,
        "dijkstra": dijkstra_result,
        "same_cost": _same_cost(astar_result, dijkstra_result),
        "astar_expanded_fewer_or_equal": (
            astar_result.nodes_expanded <= dijkstra_result.nodes_expanded
        ),
    }


def _same_cost(left: RouteResult, right: RouteResult) -> bool:
    if not left.found and not right.found:
        return True
    if left.found != right.found:
        return False
    return abs(left.cost - right.cost) < 1e-6
