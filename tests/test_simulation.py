"""Tests for Module 6: the emergency simulation."""

import pytest

from src.campus_evac.environment import load_campus
from src.campus_evac.environment.hazards import HazardEvent
from src.campus_evac.planning.csp_allocator import StudentGroup
from src.campus_evac.simulation.engine import Simulation, run_simulation
from src.campus_evac.simulation.scenarios import SCENARIOS, Scenario, random_scenario


@pytest.mark.parametrize("name", SCENARIOS)
def test_sample_scenarios_finish_within_limits(name):
    sim = Simulation(SCENARIOS[name])
    result = sim.run()
    assert result.complete and result.completion_time > 0
    for u, v, data in sim.campus.G.edges(data=True):
        assert (
            result.peak_occupancy.get("-".join(sorted((u, v))), 0) <= data["capacity"]
        )
        assert data["congestion"] == 0  # every corridor emptied
    for exit_id, load in sim.coordinator.exit_load().items():
        assert load <= result.exit_capacity[exit_id]


def test_runs_are_reproducible():
    assert run_simulation(random_scenario(7)) == run_simulation(random_scenario(7))


def test_blocked_corridor_triggers_replanning():
    result = run_simulation(SCENARIOS["blocked_exit"])
    assert sum(g.replans for g in result.groups) > 0
    assert all(g.exit_id != "E_N" for g in result.groups)


def test_smoke_report_changes_an_agents_route():
    groups = (StudentGroup("G1", "SPT", 8),)
    events = (HazardEvent(0, "smoke", "SPT", "E_E"),)
    calm = run_simulation(Scenario("a", groups=groups))
    smoky = run_simulation(Scenario("b", events, groups=groups))
    assert calm.groups[0].route == ["SPT", "E_E"]
    assert smoky.groups[0].route == ["SPT", "J_E", "E_E"]


def test_full_corridor_makes_groups_queue():
    groups = tuple(StudentGroup(f"G{i}", "AUD", 10) for i in range(2))
    result = run_simulation(Scenario("queue", groups=groups))
    assert sorted(g.queue_time for g in result.groups)[1] > 0


def test_cut_off_group_is_reported_not_completed():
    events = tuple(
        HazardEvent(0, "block", "LIB", n) for n in load_campus().G.neighbors("LIB")
    )
    result = run_simulation(Scenario("cut", events, (StudentGroup("G1", "LIB", 5),)))
    assert result.evacuated == 0 and result.completion_time is None
