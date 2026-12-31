import pytest
from streamlit.testing.v1 import AppTest

from src.campus_evac.simulation.scenarios import Scenario
from src.campus_evac.viz import setup
from src.campus_evac.viz.live import LiveSimulation


def _sim(settings):
    campus, groups = setup.build(settings)
    return LiveSimulation(Scenario("t", groups=groups), campus=campus)


def test_admin_and_labs_have_groups():
    _, groups = setup.build(setup.defaults())
    assert {"ADM", "LAB"} <= {g.building for g in groups}


def test_assembly_points_can_be_exits():
    settings = setup.defaults()
    settings["exits"] = {
        e: (0 if e.startswith("E_") else 200) for e in settings["exits"]
    }
    settings["extra_exits"] = ["A_N", "A_P"]
    sim = _sim(settings)
    sim.advance(1800)
    assert sim.finished
    assert {r["exit"] for r in sim.agent_rows()} <= {"A_N", "A_P"}


def test_students_cannot_exceed_building_capacity():
    settings = setup.defaults()
    settings["buildings"]["ADM"] = (5, 10)
    with pytest.raises(ValueError):
        setup.build(settings)


def test_all_corridors_can_be_changed_at_once():
    sim = _sim(setup.defaults())
    pairs = setup.defaults()["corridors"]
    assert setup.apply_conditions(sim, {c: (True, False, 0) for c in pairs}) == len(
        pairs
    )
    assert all(sim.campus.is_blocked(u, v) for u, v in pairs)
    setup.apply_conditions(sim, {c: (False, False, 0) for c in pairs})
    sim.advance(1800)
    assert sim.finished


def test_tables_buttons_work_in_app():
    app = AppTest.from_file("../app.py", default_timeout=30).run()
    for key in ["apply_conditions", "apply_setup", "restore"]:
        app.button(key=key).click().run()
        assert not app.exception, key
