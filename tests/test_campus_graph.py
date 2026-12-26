"""Tests for Module 1: campus graph creation, edge fields, blocked paths."""

from pathlib import Path

import pytest

from src.campus_evac.environment.campus_graph import (
    REQUIRED_EDGE_ATTRS,
    CampusGraph,
    CampusGraphError,
    load_campus,
)

# Tiny campus used so tests do not depend on the full 20-node map.
TINY = {
    "meta": {"name": "Tiny", "walking_speed_mps": 1.4},
    "nodes": [
        {
            "id": "B1",
            "type": "building",
            "label": "Hall",
            "x": 0,
            "y": 1,
            "capacity": 10,
        },
        {
            "id": "J1",
            "type": "junction",
            "label": "Yard",
            "x": 1,
            "y": 1,
            "capacity": 8,
        },
        {"id": "E1", "type": "exit", "label": "Gate", "x": 2, "y": 1, "capacity": 5},
        {
            "id": "A1",
            "type": "assembly",
            "label": "Field",
            "x": 3,
            "y": 1,
            "capacity": 50,
        },
        # Padding nodes so a custom tiny graph can stay under the 15-node rule
        # only when we test the *sample* file. Tiny dict is for from_dict errors
        # and helpers that we call after building via from_dict — but from_dict
        # enforces >= 15 nodes. So the happy-path unit tests use the sample JSON,
        # and extra nodes are added here for a second valid mini-campus.
        *[
            {
                "id": f"P{i}",
                "type": "junction",
                "label": f"Pad {i}",
                "x": i,
                "y": 0,
                "capacity": 4,
            }
            for i in range(11)
        ],
    ],
    "edges": [
        {
            "source": "B1",
            "target": "J1",
            "distance": 14,
            "capacity": 4,
            "congestion": 0,
            "travel_time": 10.0,
            "blocked": False,
        },
        {
            "source": "J1",
            "target": "E1",
            "distance": 14,
            "capacity": 4,
            "congestion": 0,
            "travel_time": 10.0,
            "blocked": False,
        },
        {
            "source": "E1",
            "target": "A1",
            "distance": 14,
            "capacity": 6,
            "congestion": 0,
            "travel_time": 10.0,
            "blocked": False,
        },
        # Chain padding so the graph stays connected.
        {
            "source": "B1",
            "target": "P0",
            "distance": 10,
            "capacity": 3,
            "congestion": 0,
            "blocked": False,
        },
        *[
            {
                "source": f"P{i}",
                "target": f"P{i + 1}",
                "distance": 10,
                "capacity": 3,
                "congestion": 0,
                "blocked": False,
            }
            for i in range(10)
        ],
    ],
}


def test_sample_campus_has_at_least_15_nodes_and_all_types():
    campus = load_campus()
    stats = campus.summary()
    assert stats["nodes"] >= 15
    assert stats["buildings"] >= 1
    assert stats["junctions"] >= 1
    assert stats["exits"] >= 1
    assert stats["assembly_points"] >= 1
    assert stats["edges"] >= 1


def test_sample_campus_file_exists():
    path = Path(__file__).resolve().parents[1] / "data" / "campus_graph.json"
    assert path.is_file()
    campus = CampusGraph.from_json(path)
    assert campus.name


def test_every_edge_has_required_properties():
    campus = load_campus()
    for source, target in campus.G.edges:
        data = campus.edge_data(source, target)
        assert set(data) == set(REQUIRED_EDGE_ATTRS)
        assert data["distance"] > 0
        assert data["capacity"] > 0
        assert data["congestion"] >= 0
        assert data["travel_time"] > 0
        assert isinstance(data["blocked"], bool)


def test_tiny_campus_from_dict_creates_networkx_graph():
    campus = CampusGraph.from_dict(TINY)
    assert campus.G.number_of_nodes() >= 15
    assert "B1" in campus.buildings()
    assert "E1" in campus.exits()
    assert campus.has_walkable_path("B1", "A1")


def test_blocked_edge_removes_walkable_path():
    campus = CampusGraph.from_dict(TINY)
    assert campus.has_walkable_path("B1", "A1")

    # Close the only corridor from the hall into the yard chain toward the exit.
    campus.set_blocked("B1", "J1", True)
    assert campus.is_blocked("B1", "J1")
    assert not campus.has_walkable_path("B1", "A1")

    # The edge is still *stored* on the full graph (closed, not deleted).
    assert campus.G.has_edge("B1", "J1")
    assert not campus.walkable_graph().has_edge("B1", "J1")

    campus.set_blocked("B1", "J1", False)
    assert campus.has_walkable_path("B1", "A1")


def test_congestion_updates_travel_time_and_rejects_overload():
    campus = CampusGraph.from_dict(TINY)
    before = campus.edge_data("J1", "E1")["travel_time"]
    campus.set_congestion("J1", "E1", 2)
    after = campus.edge_data("J1", "E1")["travel_time"]
    assert after > before
    assert campus.edge_data("J1", "E1")["congestion"] == 2

    with pytest.raises(CampusGraphError):
        campus.set_congestion("J1", "E1", 99)


def test_missing_node_type_is_rejected():
    bad = {
        "nodes": [{"id": "X", "type": "spaceship", "x": 0, "y": 0}],
        "edges": [{"source": "X", "target": "X", "distance": 1, "capacity": 1}],
    }
    with pytest.raises(CampusGraphError):
        CampusGraph.from_dict(bad)


def test_travel_time_is_computed_when_omitted():
    campus = CampusGraph.from_dict(TINY)
    # P0-P1 omitted travel_time in JSON-like dict → loader fills it in.
    data = campus.edge_data("P0", "P1")
    assert data["travel_time"] > 0
    expected = round(10 / campus.walking_speed_mps, 1)
    assert data["travel_time"] == expected
