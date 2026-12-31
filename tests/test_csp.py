from itertools import pairwise, product

import pytest

from src.campus_evac.environment import load_campus
from src.campus_evac.planning import find_route
from src.campus_evac.planning.csp_allocator import (
    SAMPLE_GROUPS,
    StudentGroup,
    allocate_exits,
)


def _block_all(campus, node):
    for neighbor in list(campus.G.neighbors(node)):
        campus.set_blocked(node, neighbor)


def test_valid_assignment_respects_capacity():
    report = allocate_exits(load_campus(), SAMPLE_GROUPS, waves=2)
    assert report.complete
    assert len(report.assignments) == len(SAMPLE_GROUPS)
    for exit_id, load in report.exit_load.items():
        assert load <= report.exit_capacity[exit_id]
    for a in report.assignments:
        assert a.route[0] == a.group.building
        assert a.route[-1] == a.exit_id


def test_cost_is_optimal_compared_with_brute_force():
    campus = load_campus()
    groups = [StudentGroup(f"G{i}", "LIB", 10) for i in range(4)]
    exits = campus.exits()
    costs = {e: find_route(campus, "LIB", e).cost for e in exits}
    best = min(
        sum(10 * costs[e] for e in choice)
        for choice in product(exits, repeat=4)
        if all(10 * choice.count(e) <= campus.G.nodes[e]["capacity"] for e in exits)
    )
    assert allocate_exits(campus, groups).total_cost == pytest.approx(best)


def test_insufficient_capacity_is_reported():
    groups = [StudentGroup(f"G{i}", "LIB", 10) for i in range(9)]  # 90 > 70
    report = allocate_exits(load_campus(), groups)
    assert not report.complete
    assert sum(report.exit_load.values()) == 60  # groups cannot be split
    assert {reason for _, reason in report.unassigned} == {"not enough exit capacity"}


def test_more_waves_place_everyone():
    groups = [StudentGroup(f"G{i}", "LIB", 10) for i in range(9)]
    assert allocate_exits(load_campus(), groups, waves=2).complete


def test_oversized_group():
    report = allocate_exits(load_campus(), [StudentGroup("BIG", "LIB", 50)])
    assert "split it" in report.unassigned[0][1]


def test_blocked_exit_is_avoided():
    campus = load_campus()
    _block_all(campus, "E_N")
    report = allocate_exits(campus, [StudentGroup("G1", "LIB", 10)])
    assert report.complete
    assert report.assignments[0].exit_id != "E_N"
    route = report.assignments[0].route
    assert not any(campus.is_blocked(u, v) for u, v in pairwise(route))


def test_cut_off_building():
    campus = load_campus()
    _block_all(campus, "LIB")
    report = allocate_exits(campus, [StudentGroup("G1", "LIB", 10)])
    assert report.unassigned[0][1] == "no open route to any exit"


def test_congestion_changes_the_choice():
    campus = load_campus()
    groups = [StudentGroup("G1", "LIB", 10)]
    assert allocate_exits(campus, groups).assignments[0].exit_id == "E_N"
    for u, v in [("LIB", "J_N"), ("J_N", "E_N")]:
        campus.set_congestion(u, v, campus.G.edges[u, v]["capacity"])
    assert allocate_exits(campus, groups).assignments[0].exit_id != "E_N"


@pytest.mark.parametrize(
    "group", [StudentGroup("G", "E_N", 5), StudentGroup("G", "LIB", 0)]
)
def test_bad_input_is_rejected(group):
    with pytest.raises(ValueError):
        allocate_exits(load_campus(), [group])
