"""Baselines, comparison, and regressions found in the final review."""

from streamlit.testing.v1 import AppTest

from src.campus_evac.evaluation.baselines import PLANNERS
from src.campus_evac.evaluation.experiments import run, summarise
from src.campus_evac.planning.csp_allocator import StudentGroup
from src.campus_evac.simulation.scenarios import SCENARIOS, Scenario
from src.campus_evac.viz import setup
from src.campus_evac.viz.live import LiveSimulation


def _sim(groups=None, settings=None):
    campus, default_groups = setup.build(settings or setup.defaults())
    return LiveSimulation(Scenario("t", groups=groups or default_groups), campus=campus)


def test_every_planner_finishes_the_calm_scenario():
    rows = run([SCENARIOS["calm"]])
    assert [r["success_pct"] for r in rows] == [100.0] * len(PLANNERS)


def test_fixed_route_is_trapped_by_a_permanent_blockage():
    rows = {r["planner"]: r for r in run([SCENARIOS["blocked_exit"]])}
    assert rows["Fixed route"]["success_pct"] < 100
    assert rows["Shortest path"]["success_pct"] == 100
    assert summarise(list(rows.values()))[0]["time_s"] is None


def test_repeated_block_reports_do_not_crash():
    sim = _sim()
    for _ in range(30):
        sim.apply("block", "LIB", "J_Q")
    sim.advance(1800)
    assert sim.finished


def test_one_bystander_does_not_trap_a_large_group():
    sim = _sim()
    sim.set_crowd("AUD", "E_S", 1)
    sim.advance(1800)
    assert sim.finished


def test_reassignment_to_the_exit_being_passed_through():
    settings = setup.defaults()
    settings["extra_exits"] = ["A_P"]
    settings["exits"].update({"E_N": 0, "E_W": 0, "E_E": 0, "E_S": 0})
    sim = _sim((StudentGroup("G", "AUD", 10),), settings)
    sim.advance(3)
    sim.coordinator.capacity["E_S"] = 40
    sim.replan()
    sim.advance(100)
    assert sim.finished


def test_comparison_button():
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    app.button(key="compare").click().run()
    assert not app.exception and len(app.dataframe) >= 2
