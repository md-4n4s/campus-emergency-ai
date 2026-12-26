"""How expensive is one walkable path?

A* and Dijkstra share this formula so the comparison is fair.

Cost of an edge:

    cost = (distance_weight * distance)
         + (time_weight * travel_time)
           * (1 + congestion_weight * congestion / capacity)

- *distance* — metres of walking
- *travel_time* — seconds (already slower when the environment module
  raised congestion)
- *congestion / capacity* — extra penalty so crowded corridors look worse

Blocked edges are **not** given a cost. They are removed before search
(see ``CampusGraph.walkable_graph``).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class CostWeights:
    """Tunable knobs. Defaults treat metres and seconds equally."""

    distance: float = 1.0
    travel_time: float = 1.0
    congestion: float = 1.0


DEFAULT_WEIGHTS = CostWeights()


def edge_cost(attrs: dict[str, Any], weights: CostWeights = DEFAULT_WEIGHTS) -> float:
    """Return a non-negative cost for one NetworkX edge attribute dict."""
    distance = float(attrs["distance"])
    travel_time = float(attrs["travel_time"])
    congestion = float(attrs.get("congestion", 0))
    capacity = float(attrs["capacity"])
    load = congestion / capacity if capacity else 0.0
    time_part = weights.travel_time * travel_time * (1.0 + weights.congestion * load)
    return weights.distance * distance + time_part
