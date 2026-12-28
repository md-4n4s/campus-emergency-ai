"""Tests for Module 4: several agents working together."""

from src.campus_evac.agents.coordinator_agent import CoordinatorAgent
from src.campus_evac.agents.evacuee_agent import Status
from src.campus_evac.environment import load_campus
from src.campus_evac.planning.csp_allocator import SAMPLE_GROUPS, StudentGroup


def _team(groups=SAMPLE_GROUPS, waves=1):
    return CoordinatorAgent(load_campus(), groups, waves=waves)


def _within_capacity(team):
    load = team.exit_load()
    return all(load[e] <= team.capacity[e] for e in load)


def test_every_agent_arrives():
    team = _team()
    team.run()
    assert all(a.status is Status.ARRIVED for a in team.agents)
    assert all(a.location == a.exit_id and a.progress == 1.0 for a in team.agents)
    assert _within_capacity(team)


def test_agent_observes_blocked_and_open_paths():
    team = _team([StudentGroup("G1", "LIB", 10)])
    team.campus.set_blocked("LIB", "J_Q")
    seen = team.agents[0].observe(team.campus)
    assert seen.location == "LIB"
    assert seen.blocked_paths == ["J_Q"]
    assert "J_N" in seen.open_paths


def test_replans_mid_route_without_overfilling():
    team = _team(waves=2)

    def block(time, campus):
        if time == 2:
            campus.set_blocked("J_N", "E_N")

    while True:
        block(team.time + 1, team.campus)
        moved = team.step()
        assert _within_capacity(team)
        if not moved:
            break
    assert all(a.status is Status.ARRIVED for a in team.agents)
    assert all(a.exit_id != "E_N" for a in team.agents)
    assert any(a.replans for a in team.agents)


def test_detour_keeps_the_same_exit():
    team = _team([StudentGroup("G1", "CS", 10)])
    agent = team.agents[0]
    exit_id, u, v = agent.exit_id, agent.path[0], agent.path[1]
    team.campus.set_blocked(u, v)
    team.run()
    assert agent.exit_id == exit_id and agent.status is Status.ARRIVED
    assert agent.replans == 1


def test_no_room_leaves_agent_stranded_not_overfilled():
    groups = [StudentGroup(f"G{i}", "LIB", 15) for i in range(4)]
    team = _team(groups)
    team.campus.set_blocked("J_N", "E_N")
    team.run()
    assert any(a.status is Status.STRANDED for a in team.agents)
    assert _within_capacity(team)


def test_progress_stays_incomplete_when_stranded_mid_route():
    team = _team([StudentGroup("G1", "LIB", 10)])
    agent = team.agents[0]
    team.step()  # leave the building; route is only partly walked
    assert agent.status is Status.MOVING
    assert 0.0 < agent.progress < 1.0
    for neighbor in list(team.campus.G.neighbors(agent.location)):
        team.campus.set_blocked(agent.location, neighbor)
    team.run()
    assert agent.status is Status.STRANDED
    assert agent.progress == 0.0


def test_stranded_agent_recovers_when_path_reopens():
    team = _team([StudentGroup("G1", "LIB", 10)])
    team.campus.set_blocked("LIB", "J_N")
    team.campus.set_blocked("LIB", "J_Q")
    team.run()
    assert team.agents[0].status is Status.STRANDED
    team.campus.set_blocked("LIB", "J_N", False)
    team.run()
    assert team.agents[0].status is Status.ARRIVED
