import itertools

import numpy as np
import pytest

from src.campus_evac.environment import load_campus
from src.campus_evac.reasoning.probabilistic import (
    PRIOR,
    SENSOR,
    UncertaintyModel,
    posterior,
    slowdown_stats,
)


def test_probability_tables_are_valid():
    assert PRIOR.sum() == pytest.approx(1)
    assert np.allclose(SENSOR.sum(axis=1), 1)


def test_bayes_update_matches_hand_calculation():
    joint = np.array([0.90 * 0.06, 0.08 * 0.70, 0.02 * 0.25])
    assert np.allclose(posterior(["smoke"]), joint / joint.sum())


def test_evidence_moves_belief():
    assert posterior(["smoke"])[1] > PRIOR[1]
    assert posterior(["obstruction"] * 2)[2] > 0.9
    assert posterior(["no_smoke"])[0] > PRIOR[0]


def test_slowdown_mean_and_std():
    mean, std = slowdown_stats(np.array([0.5, 0.5, 0.0]))
    assert (mean, std) == pytest.approx((1.5, 0.5))


def test_smoke_changes_the_route_without_editing_the_campus():
    campus = load_campus()
    model = UncertaintyModel(campus)
    before = model.find_route("SPT")
    time_before = campus.edge_data("SPT", "E_E")["travel_time"]
    for _ in range(2):
        model.observe("E_E", "SPT", "smoke")  # either direction works
    after = model.find_route("SPT")
    assert before.path == ["SPT", "E_E"]
    assert after.path != before.path
    assert campus.edge_data("SPT", "E_E")["travel_time"] == time_before


def test_risk_aversion_changes_the_route():
    model = UncertaintyModel(load_campus())
    for report in ("smoke", "no_smoke"):  # conflicting reports
        model.observe("SPT", "E_E", report)
    neutral = model.find_route("SPT", risk_aversion=0)
    careful = model.find_route("SPT", risk_aversion=2)
    assert neutral.path == ["SPT", "E_E"]
    assert careful.path == ["SPT", "J_E", "E_E"]


def test_hard_block_makes_open_probability_zero():
    campus = load_campus()
    campus.set_blocked("SPT", "E_E")
    model = UncertaintyModel(campus)
    assert model.open_probability(["SPT", "E_E"]) == 0.0
    assert model.simulate(["SPT", "E_E"], trials=200)["open_fraction"] == 0.0


def test_known_blocked_corridor_is_still_ignored():
    campus = load_campus()
    campus.set_blocked("SPT", "E_E")
    path = UncertaintyModel(campus).find_route("SPT").path
    assert ("SPT", "E_E") not in itertools.pairwise(path)


def test_simulation_agrees_with_exact_probability():
    model = UncertaintyModel(load_campus())
    model.observe("SPT", "E_E", "obstruction")
    path = ["SPT", "E_E"]
    sim = model.simulate(path, trials=50_000)
    assert sim["open_fraction"] == pytest.approx(model.open_probability(path), abs=0.01)


def test_unknown_report_is_rejected():
    with pytest.raises(ValueError):
        UncertaintyModel(load_campus()).observe("SPT", "E_E", "aliens")
