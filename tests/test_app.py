from streamlit.testing.v1 import AppTest

from src.campus_evac.simulation.engine import run_simulation
from src.campus_evac.simulation.scenarios import SCENARIOS
from src.campus_evac.viz.live import LiveSimulation


def test_stepping_gives_the_same_result_as_the_engine():
    for scenario in SCENARIOS.values():
        live = LiveSimulation(scenario)
        live.advance(1800)
        expected = {g.group_id: g.arrival_time for g in run_simulation(scenario).groups}
        assert {r["id"]: r["arrived"] for r in live.agent_rows()} == expected


def test_crowd_fills_and_frees_a_corridor():
    sim = LiveSimulation(SCENARIOS["calm"])
    assert sim.set_crowd("J_N", "LIB", 5) == 5
    assert sim.campus.edge_data("J_N", "LIB")["congestion"] == 5
    assert sim.set_crowd("J_N", "LIB", 0) == 0
    sim.advance(1800)
    assert sim.finished


def test_blocking_mid_run_changes_a_route():
    sim = LiveSimulation(SCENARIOS["calm"])
    sim.advance(5)
    sim.apply("block", "E_N", "J_N")
    assert any(r["replans"] for r in sim.agent_rows())
    sim.advance(1800)
    assert sim.finished


def test_app_controls_work():
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not app.exception
    for key in ["step", "block", "smoke", "clear", "congest", "replan", "finish"]:
        app.button(key=key).click().run()
        assert not app.exception, key
    assert app.session_state["sim"].finished
    app.button(key="reset").click().run()
    assert app.session_state["sim"].env.now == 0
