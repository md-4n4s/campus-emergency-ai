"""The planners may differ in decisions, never in physical conditions."""

from dataclasses import replace

import pytest
from streamlit.testing.v1 import AppTest

from src.campus_evac.environment import load_campus
from src.campus_evac.environment.hazards import HazardEvent
from src.campus_evac.evaluation.baselines import PLANNERS
from src.campus_evac.evaluation.experiments import compare, run, summarise
from src.campus_evac.planning.csp_allocator import StudentGroup
from src.campus_evac.simulation.scenarios import Conditions, Scenario, random_scenario
from src.campus_evac.viz.live import LiveSimulation

SHORTEST, FIXED = PLANNERS["Shortest path"], PLANNERS["Fixed route"]
DIRECT = frozenset(("SPT", "E_E"))  # Sports Complex's nearest exit
ONE = (StudentGroup("G", "SPT", 8),)
CALM = Conditions()


def corridor(**kwargs):
    """A campus where SPT has a single way out, so no planner has a choice."""
    campus = load_campus()
    for n in list(campus.G.neighbors("SPT")):
        if n != "E_E":
            campus.G.remove_edge("SPT", n)
    for key, value in kwargs.items():
        campus.G.edges["SPT", "E_E"][key] = value
    return campus


def seconds(cls, initial=CALM, **kwargs):
    scenario = Scenario("t", groups=ONE, initial=initial)
    return cls(scenario, campus=corridor(**kwargs)).run().completion_time


def walked(cls, **scenario):
    return cls(Scenario("t", groups=ONE, **scenario)).run().groups[0]


def test_smoke_slows_every_planner_equally():
    smoke = Conditions(smoky=frozenset([DIRECT]))
    for cls in PLANNERS.values():
        assert seconds(cls, smoke) == pytest.approx(2 * seconds(cls), abs=0.11)


def test_crowding_and_capacity_slow_every_planner_equally():
    for people, extra in ((5, {"capacity": 10}), (2, {"capacity": 4})):
        crowd = Conditions(crowd=((DIRECT, people),))
        results = {seconds(c, crowd, **extra) for c in PLANNERS.values()}
        assert len(results) == 1
        assert results.pop() > seconds(SHORTEST, **extra)


def test_full_corridor_blocks_every_planner():
    crowd = Conditions(crowd=((DIRECT, 10),))
    assert [seconds(c, crowd, capacity=10) for c in PLANNERS.values()] == [None] * 3


def test_waiting_for_corridor_space_is_the_same_for_every_planner():
    groups = tuple(StudentGroup(f"G{i}", "SPT", 8) for i in range(2))
    waits = []
    for cls in PLANNERS.values():
        result = cls(Scenario("t", groups=groups), campus=corridor(capacity=8)).run()
        waits.append(sorted(g.queue_time for g in result.groups))
    assert waits[0] == waits[1] == waits[2] and waits[0][1] > 0


@pytest.mark.parametrize(
    "initial",
    [Conditions(smoky=frozenset([DIRECT])), Conditions(crowd=((DIRECT, 5),))],
)
def test_shortest_path_ignores_smoke_and_crowding_when_routing(initial):
    assert walked(SHORTEST, initial=initial).route == ["SPT", "E_E"]
    later = walked(SHORTEST, events=(HazardEvent(0, "smoke", "SPT", "E_E"),))
    assert later.route == ["SPT", "E_E"] and later.replans == 0


def test_shortest_path_replans_only_for_its_own_route():
    elsewhere = walked(SHORTEST, events=(HazardEvent(0, "block", "LIB", "J_Q"),))
    assert elsewhere.route == ["SPT", "E_E"] and elsewhere.replans == 0
    own = walked(SHORTEST, events=(HazardEvent(0, "block", "SPT", "E_E"),))
    assert own.route[-1] != "SPT" and own.route != ["SPT", "E_E"] and own.replans == 1


@pytest.mark.parametrize(
    "scenario",
    [
        {"events": (HazardEvent(0, "block", "SPT", "E_E"),)},
        {"initial": Conditions(blocked=frozenset([DIRECT]))},
    ],
)
def test_fixed_route_never_changes_and_waits(scenario):
    sim = FIXED(Scenario("t", groups=ONE, **scenario))
    assert sim.coordinator.agents[0].path == ["SPT", "E_E"]
    result = sim.run()
    assert result.evacuated == 0 and result.groups[0].replans == 0


def test_exit_capacity_is_enforced_for_every_planner():
    for row in run([Scenario("one_wave", waves=1)]):
        assert row["over_capacity"] == 0
    rows = {r["planner"]: r for r in compare(Scenario("one_wave", waves=1))}
    assert rows["Shortest path"]["turned_away"] > 0
    assert rows["Shortest path"]["success_pct"] < 100
    assert rows["Shortest path"]["time_s"] is rows["Shortest path"]["wait_s"] is None


def test_every_planner_starts_in_the_same_environment():
    initial = Conditions(
        blocked=frozenset([frozenset(("J_N", "E_N"))]),
        smoky=frozenset([DIRECT]),
        crowd=((frozenset(("LIB", "J_Q")), 3),),
    )
    scenario = replace(random_scenario(3), initial=initial)
    sims = [cls(scenario) for cls in PLANNERS.values()]

    def state(sim):
        levels = {k: c.level for k, c in sim.corridors.items()}
        return list(sim.campus.G.edges(data=True)), sim.smoky, sim.crowd, levels

    assert state(sims[0]) == state(sims[1]) == state(sims[2])
    assert len({id(s.campus) for s in sims}) == 3


def test_live_changes_are_captured_without_touching_the_live_run():
    live = LiveSimulation(Scenario("t", (HazardEvent(10, "block", "J_N", "E_N"),)))
    live.advance(15)
    live.apply("clear", "J_N", "E_N")  # overrides the scheduled block
    live.apply("block", "LIB", "J_Q")
    live.apply("smoke", "SPT", "E_E")
    live.set_crowd("AUD", "E_S", 4)

    def snapshot():
        edges = [(u, v, dict(d)) for u, v, d in live.campus.G.edges(data=True)]
        return live.env.now, live.agent_rows(), edges, dict(live.crowd)

    before = snapshot()
    same = live.comparison_scenario()
    assert same.events == ()
    assert same.initial.blocked == {frozenset(("LIB", "J_Q"))}
    assert same.initial.smoky == {DIRECT}
    assert same.initial.crowd == ((frozenset(("AUD", "E_S")), 4),)
    fresh = LiveSimulation(same)
    assert fresh.env.now == 0 and fresh.evacuated == 0
    assert all(r["from"].isalpha() for r in fresh.agent_rows())  # in buildings
    compare(same)
    assert snapshot() == before


def test_untouched_scheduled_events_keep_their_time():
    event = HazardEvent(10, "block", "J_N", "E_N")
    same = LiveSimulation(Scenario("t", (event,))).comparison_scenario()
    assert same.events == (event,) and same.initial == Conditions()


def test_seeded_experiments_are_reproducible_and_paired():
    cases = lambda: [random_scenario(s) for s in range(5)]
    rows = run(cases())
    assert rows == run(cases())
    assert len({r["scenario"] for r in rows}) == 5 and len(rows) == 15
    assert {r["scenarios"] for r in summarise(rows)} == {5}


def test_app_comparison_includes_live_block():
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    app.button(key="block").click().run()
    app.button(key="compare").click().run()
    assert not app.exception
    assert any(
        "Blocked: " in m.value and "Blocked: none" not in m.value for m in app.markdown
    )
