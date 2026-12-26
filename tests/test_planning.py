from src.campus_evac.environment import load_campus
from src.campus_evac.environment.campus_graph import CampusGraph
from src.campus_evac.planning import (
    astar_search,
    compare_planners,
    dijkstra_search,
    find_route,
)

# Small but valid campus (≥15 nodes, all types, connected).
# Layout (west → east):  START --cheap--> J -- E_NEAR
#                        START --dear --> K -- E_FAR
# Blocking START-J isolates the cheap exit; blocking both isolates START.
ROUTING_CAMPUS = {
    "meta": {"name": "Routing yard", "walking_speed_mps": 1.4},
    "nodes": [
        {
            "id": "START",
            "type": "building",
            "label": "Hall",
            "x": 0,
            "y": 0,
            "capacity": 10,
        },
        {
            "id": "J",
            "type": "junction",
            "label": "Near yard",
            "x": 10,
            "y": 0,
            "capacity": 8,
        },
        {
            "id": "K",
            "type": "junction",
            "label": "Far yard",
            "x": 0,
            "y": 10,
            "capacity": 8,
        },
        {
            "id": "E_NEAR",
            "type": "exit",
            "label": "Near exit",
            "x": 20,
            "y": 0,
            "capacity": 5,
        },
        {
            "id": "E_FAR",
            "type": "exit",
            "label": "Far exit",
            "x": 0,
            "y": 20,
            "capacity": 5,
        },
        {
            "id": "A1",
            "type": "assembly",
            "label": "Field",
            "x": 25,
            "y": 0,
            "capacity": 50,
        },
        *[
            {
                "id": f"P{i}",
                "type": "junction",
                "label": f"Pad {i}",
                "x": i,
                "y": -5,
                "capacity": 4,
            }
            for i in range(9)
        ],
    ],
    "edges": [
        {
            "source": "START",
            "target": "J",
            "distance": 10,
            "capacity": 4,
            "congestion": 0,
            "travel_time": 7.1,
            "blocked": False,
        },
        {
            "source": "J",
            "target": "E_NEAR",
            "distance": 10,
            "capacity": 4,
            "congestion": 0,
            "travel_time": 7.1,
            "blocked": False,
        },
        {
            "source": "START",
            "target": "K",
            "distance": 15,
            "capacity": 4,
            "congestion": 0,
            "travel_time": 10.7,
            "blocked": False,
        },
        {
            "source": "K",
            "target": "E_FAR",
            "distance": 15,
            "capacity": 4,
            "congestion": 0,
            "travel_time": 10.7,
            "blocked": False,
        },
        {
            "source": "E_NEAR",
            "target": "A1",
            "distance": 8,
            "capacity": 6,
            "congestion": 0,
            "travel_time": 5.7,
            "blocked": False,
        },
        {
            "source": "START",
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
            for i in range(8)
        ],
    ],
}


def _yard() -> CampusGraph:
    return CampusGraph.from_dict(ROUTING_CAMPUS)


def test_astar_normal_route_to_single_exit():
    campus = _yard()
    result = find_route(campus, "START", "E_NEAR")
    assert result.found
    assert result.path[0] == "START"
    assert result.path[-1] == "E_NEAR"
    assert result.path == ["START", "J", "E_NEAR"]
    assert result.cost > 0
    assert result.algorithm == "astar"


def test_astar_chooses_cheapest_of_multiple_exits():
    campus = _yard()
    result = find_route(campus, "START", ["E_NEAR", "E_FAR"])
    assert result.found
    assert result.destination == "E_NEAR"
    assert "E_FAR" not in result.path


def test_find_route_defaults_to_all_emergency_exits():
    campus = _yard()
    result = find_route(campus, "START")
    assert result.found
    assert result.destination in campus.exits()
    assert result.destination == "E_NEAR"


def test_blocked_edge_is_ignored_and_detour_is_used():
    campus = _yard()
    campus.set_blocked("START", "J", True)
    result = find_route(campus, "START", ["E_NEAR", "E_FAR"])
    assert result.found
    assert result.destination == "E_FAR"
    assert "J" not in result.path
    # The blocked corridor must not appear in the walkable path.
    assert result.path == ["START", "K", "E_FAR"]


def test_unreachable_destination_returns_not_found():
    campus = _yard()
    campus.set_blocked("START", "J", True)
    campus.set_blocked("START", "K", True)
    result = find_route(campus, "START", ["E_NEAR", "E_FAR"])
    assert not result.found
    assert result.path == []
    assert result.cost == float("inf")
    assert "No walkable route" in result.message


def test_already_at_exit():
    campus = _yard()
    result = find_route(campus, "E_NEAR", "E_NEAR")
    assert result.found
    assert result.path == ["E_NEAR"]
    assert result.cost == 0.0


def test_congestion_can_change_the_chosen_route():
    campus = _yard()
    empty = find_route(campus, "START", ["E_NEAR", "E_FAR"])
    assert empty.destination == "E_NEAR"

    # Fill the cheap corridor so its cost blows up.
    campus.set_congestion("START", "J", 4)
    campus.set_congestion("J", "E_NEAR", 4)
    crowded = find_route(campus, "START", ["E_NEAR", "E_FAR"])
    assert crowded.found
    assert crowded.destination == "E_FAR"
    assert crowded.cost > empty.cost


def test_astar_matches_dijkstra_cost_on_sample_campus():
    campus = load_campus()
    table = compare_planners(campus, "LIB", campus.exits())
    assert table["astar"].found
    assert table["dijkstra"].found
    assert table["same_cost"]
    assert table["astar_expanded_fewer_or_equal"]


def test_dijkstra_also_avoids_blocked_paths():
    campus = _yard()
    campus.set_blocked("START", "J", True)
    result = dijkstra_search(campus, "START", ["E_NEAR", "E_FAR"])
    assert result.found
    assert result.destination == "E_FAR"
    assert result.algorithm == "dijkstra"


def test_astar_search_explicit_api():
    campus = _yard()
    result = astar_search(campus, "START", ["E_FAR"])
    assert result.path == ["START", "K", "E_FAR"]
