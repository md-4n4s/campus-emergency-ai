from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

import networkx as nx

NODE_TYPES = ("building", "junction", "exit", "assembly")

REQUIRED_EDGE_ATTRS = (
    "distance",
    "capacity",
    "congestion",
    "travel_time",
    "blocked",
)

# Default walking speed used when JSON omits travel_time (metres per second).
DEFAULT_WALKING_SPEED_MPS = 1.4

PROJECT_ROOT = Path(__file__).resolve().parents[3]
DEFAULT_CAMPUS_JSON = PROJECT_ROOT / "data" / "campus_graph.json"


class CampusGraphError(ValueError):
    """Raised when campus JSON is missing required data."""


class CampusGraph:
    """Thin wrapper around an undirected NetworkX graph.

    Why a wrapper?
    NetworkX already stores nodes and edges. This class adds campus-specific
    helpers (list exits, block a path, drop blocked edges) so the rest of the
    project does not repeat the same attribute names.
    """

    def __init__(
        self,
        graph: nx.Graph,
        *,
        name: str = "campus",
        walking_speed_mps: float = DEFAULT_WALKING_SPEED_MPS,
        description: str = "",
    ) -> None:
        self.G = graph
        self.name = name
        self.description = description
        self.walking_speed_mps = walking_speed_mps

    # ------------------------------------------------------------------
    # Loading
    # ------------------------------------------------------------------

    @classmethod
    def from_json(cls, path: str | Path | None = None) -> CampusGraph:
        """Read a campus file. If *path* is omitted, use data/campus_graph.json."""
        json_path = Path(path) if path is not None else DEFAULT_CAMPUS_JSON
        if not json_path.is_file():
            raise CampusGraphError(f"Campus JSON not found: {json_path}")

        with json_path.open(encoding="utf-8") as handle:
            payload = json.load(handle)
        return cls.from_dict(payload)

    @classmethod
    def from_dict(cls, payload: dict[str, Any]) -> CampusGraph:
        """Build a graph from an in-memory dictionary (same shape as the JSON)."""
        meta = payload.get("meta") or {}
        speed = float(meta.get("walking_speed_mps", DEFAULT_WALKING_SPEED_MPS))
        if speed <= 0:
            raise CampusGraphError("walking_speed_mps must be positive")

        nodes = payload.get("nodes")
        edges = payload.get("edges")
        if not nodes or not edges:
            raise CampusGraphError("JSON must contain non-empty 'nodes' and 'edges'")

        graph = nx.Graph()
        graph.graph["name"] = meta.get("name", "campus")
        graph.graph["description"] = meta.get("description", "")
        graph.graph["walking_speed_mps"] = speed

        _add_nodes(graph, nodes)
        _add_edges(graph, edges, walking_speed_mps=speed)
        _validate_graph(graph)

        return cls(
            graph,
            name=graph.graph["name"],
            walking_speed_mps=speed,
            description=graph.graph["description"],
        )

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------

    def nodes_of_type(self, node_type: str) -> list[str]:
        """Return node ids whose ``type`` attribute matches *node_type*."""
        if node_type not in NODE_TYPES:
            raise CampusGraphError(
                f"Unknown node type {node_type!r}. Expected one of {NODE_TYPES}"
            )
        return [
            node_id
            for node_id, attrs in self.G.nodes(data=True)
            if attrs.get("type") == node_type
        ]

    def buildings(self) -> list[str]:
        return self.nodes_of_type("building")

    def junctions(self) -> list[str]:
        return self.nodes_of_type("junction")

    def exits(self) -> list[str]:
        return self.nodes_of_type("exit")

    def assembly_points(self) -> list[str]:
        return self.nodes_of_type("assembly")

    def positions(self) -> dict[str, tuple[float, float]]:
        """Map node id → (x, y) for drawing."""
        return {
            node_id: (float(attrs["x"]), float(attrs["y"]))
            for node_id, attrs in self.G.nodes(data=True)
        }

    def edge_data(self, source: str, target: str) -> dict[str, Any]:
        """Return the five required attributes for one path."""
        if not self.G.has_edge(source, target):
            raise CampusGraphError(f"No path between {source!r} and {target!r}")
        attrs = dict(self.G.edges[source, target])
        return {key: attrs[key] for key in REQUIRED_EDGE_ATTRS}

    def is_blocked(self, source: str, target: str) -> bool:
        return bool(self.edge_data(source, target)["blocked"])

    def walkable_graph(self) -> nx.Graph:
        """Copy of the campus with blocked edges removed.

        Routing should run on this graph so people never walk a
        closed path.
        """
        copy = self.G.copy()
        closed = [
            (u, v)
            for u, v, data in copy.edges(data=True)
            if data.get("blocked")
        ]
        copy.remove_edges_from(closed)
        return copy

    def has_walkable_path(self, source: str, target: str) -> bool:
        """True if *source* can reach *target* without using blocked edges."""
        walkable = self.walkable_graph()
        return nx.has_path(walkable, source, target)

    # ------------------------------------------------------------------
    # Updates
    # ------------------------------------------------------------------

    def set_blocked(self, source: str, target: str, blocked: bool = True) -> None:
        """Open or close a path. Does not delete the edge from the full graph."""
        if not self.G.has_edge(source, target):
            raise CampusGraphError(f"No path between {source!r} and {target!r}")
        self.G.edges[source, target]["blocked"] = bool(blocked)

    def set_congestion(self, source: str, target: str, congestion: int) -> None:
        """How many people currently occupy the path (0 … capacity)."""
        if not self.G.has_edge(source, target):
            raise CampusGraphError(f"No path between {source!r} and {target!r}")
        if congestion < 0:
            raise CampusGraphError("congestion cannot be negative")

        capacity = int(self.G.edges[source, target]["capacity"])
        if congestion > capacity:
            raise CampusGraphError(
                f"congestion {congestion} exceeds capacity {capacity} "
                f"on {source}-{target}"
            )

        self.G.edges[source, target]["congestion"] = int(congestion)
        self.G.edges[source, target]["travel_time"] = _travel_time_with_congestion(
            distance=float(self.G.edges[source, target]["distance"]),
            walking_speed_mps=self.walking_speed_mps,
            congestion=int(congestion),
            capacity=capacity,
        )

    def summary(self) -> dict[str, Any]:
        """Counts useful for a report or a unit test."""
        return {
            "name": self.name,
            "nodes": self.G.number_of_nodes(),
            "edges": self.G.number_of_edges(),
            "buildings": len(self.buildings()),
            "junctions": len(self.junctions()),
            "exits": len(self.exits()),
            "assembly_points": len(self.assembly_points()),
            "blocked_edges": sum(
                1 for _, _, data in self.G.edges(data=True) if data.get("blocked")
            ),
        }


def load_campus(path: str | Path | None = None) -> CampusGraph:
    """Convenience alias so callers can write ``load_campus()``."""
    return CampusGraph.from_json(path)


# ----------------------------------------------------------------------
# Private helpers
# ----------------------------------------------------------------------

def _add_nodes(graph: nx.Graph, nodes: Iterable[dict[str, Any]]) -> None:
    for raw in nodes:
        node_id = raw.get("id")
        node_type = raw.get("type")
        if not node_id:
            raise CampusGraphError("Every node needs an 'id'")
        if node_type not in NODE_TYPES:
            raise CampusGraphError(
                f"Node {node_id!r} has invalid type {node_type!r}. "
                f"Use one of {NODE_TYPES}"
            )
        if "x" not in raw or "y" not in raw:
            raise CampusGraphError(f"Node {node_id!r} needs x and y for drawing")
        if node_id in graph:
            raise CampusGraphError(f"Duplicate node id {node_id!r}")

        graph.add_node(
            node_id,
            type=node_type,
            label=raw.get("label", node_id),
            x=float(raw["x"]),
            y=float(raw["y"]),
            capacity=int(raw.get("capacity", 0)),
        )


def _add_edges(
    graph: nx.Graph,
    edges: Iterable[dict[str, Any]],
    *,
    walking_speed_mps: float,
) -> None:
    for raw in edges:
        source = raw.get("source")
        target = raw.get("target")
        if source not in graph or target not in graph:
            raise CampusGraphError(
                f"Edge {source!r}-{target!r} refers to an unknown node"
            )
        if source == target:
            raise CampusGraphError(f"Self-loop is not allowed: {source!r}")
        if graph.has_edge(source, target):
            raise CampusGraphError(f"Duplicate edge {source!r}-{target!r}")

        distance = float(raw["distance"])
        capacity = int(raw["capacity"])
        congestion = int(raw.get("congestion", 0))
        blocked = bool(raw.get("blocked", False))

        if distance <= 0:
            raise CampusGraphError(f"Edge {source}-{target} distance must be > 0")
        if capacity <= 0:
            raise CampusGraphError(f"Edge {source}-{target} capacity must be > 0")
        if congestion < 0 or congestion > capacity:
            raise CampusGraphError(
                f"Edge {source}-{target} congestion must be between 0 and capacity"
            )

        if "travel_time" in raw and raw["travel_time"] is not None:
            travel_time = float(raw["travel_time"])
            if travel_time <= 0:
                raise CampusGraphError(
                    f"Edge {source}-{target} travel_time must be > 0"
                )
        else:
            travel_time = _travel_time_with_congestion(
                distance, walking_speed_mps, congestion, capacity
            )

        graph.add_edge(
            source,
            target,
            distance=distance,
            capacity=capacity,
            congestion=congestion,
            travel_time=travel_time,
            blocked=blocked,
        )


def _travel_time_with_congestion(
    distance: float,
    walking_speed_mps: float,
    congestion: int,
    capacity: int,
) -> float:
    """Seconds to walk the path. More people → slower (simple classroom model)."""
    free_flow = distance / walking_speed_mps
    load = congestion / capacity if capacity else 0.0
    return round(free_flow * (1.0 + load), 1)


def _validate_graph(graph: nx.Graph) -> None:
    if graph.number_of_nodes() < 15:
        raise CampusGraphError(
            "Campus must have at least 15 nodes (project requirement)"
        )

    types_present = {attrs.get("type") for _, attrs in graph.nodes(data=True)}
    missing = [kind for kind in NODE_TYPES if kind not in types_present]
    if missing:
        raise CampusGraphError(f"Campus is missing node types: {missing}")

    if not nx.is_connected(graph):
        raise CampusGraphError("Campus graph must be connected")

    for u, v, data in graph.edges(data=True):
        missing_attrs = [key for key in REQUIRED_EDGE_ATTRS if key not in data]
        if missing_attrs:
            raise CampusGraphError(
                f"Edge {u}-{v} is missing attributes: {missing_attrs}"
            )
