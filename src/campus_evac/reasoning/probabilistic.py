"""
Each corridor is in one hidden state: clear, smoky or blocked.
We hold a probability for each state, update it with Bayes' rule when a
report arrives, and turn it into an expected travel time for A*:

    P(state | reports)  is proportional to  P(state) * product of P(report | state)

    planning_time = t * (mean + risk_aversion * std) + P(blocked) * penalty

mean and std describe the slowdown factor, given the corridor is passable.
All probabilities below are assumed values, not measured data.
"""

from __future__ import annotations

import itertools

import numpy as np

from src.campus_evac.environment.campus_graph import CampusGraph
from src.campus_evac.planning.astar import RouteResult, find_route

STATES = ("clear", "smoky", "blocked")
REPORTS = ("no_smoke", "smoke", "obstruction")

PRIOR = np.array([0.90, 0.08, 0.02])
# Rows are true states, columns are reports: P(report | state).
SENSOR = np.array(
    [
        [0.93, 0.06, 0.01],
        [0.20, 0.70, 0.10],
        [0.05, 0.25, 0.70],
    ]
)
SLOWDOWN = np.array([1.0, 2.0])  # travel-time factor when clear / smoky
BLOCK_PENALTY_S = 120.0  # time lost if you meet a blocked corridor


def posterior(reports=(), prior=PRIOR) -> np.ndarray:
    """P(clear), P(smoky), P(blocked) after independent reports."""
    belief = np.array(prior, dtype=float)
    if belief.shape != (3,) or (belief < 0).any() or not np.isclose(belief.sum(), 1):
        raise ValueError("prior must be 3 non-negative numbers that add to 1")
    for report in reports:
        if report not in REPORTS:
            raise ValueError(f"Unknown report {report!r}; use one of {REPORTS}")
        belief = belief * SENSOR[:, REPORTS.index(report)]
        belief /= belief.sum()
    return belief


def slowdown_stats(belief: np.ndarray) -> tuple[float, float]:
    """Mean and standard deviation of the slowdown, if passable."""
    passable = belief[:2].sum()
    if np.isclose(passable, 0):
        raise ValueError("corridor is certainly blocked")
    p = belief[:2] / passable
    mean = float(p @ SLOWDOWN)
    return mean, float(np.sqrt(p @ (SLOWDOWN - mean) ** 2))


class UncertaintyModel:
    """Keeps the reports for each corridor of one campus."""

    def __init__(self, campus: CampusGraph) -> None:
        self.campus = campus
        self.reports: dict[frozenset[str], list[str]] = {}

    def observe(self, u: str, v: str, report: str) -> None:
        self.campus.edge_data(u, v)  # rejects unknown corridors
        posterior([report])  # rejects unknown reports
        self.reports.setdefault(frozenset((u, v)), []).append(report)

    def belief(self, u: str, v: str) -> np.ndarray:
        return posterior(self.reports.get(frozenset((u, v)), []))

    def planning_campus(self, risk_aversion: float = 0.0) -> CampusGraph:
        """Copy of the campus whose travel times include uncertainty and risk."""
        if risk_aversion < 0:
            raise ValueError("risk_aversion cannot be negative")
        graph = self.campus.G.copy()
        for u, v, data in graph.edges(data=True):
            belief = self.belief(u, v)
            if np.isclose(belief[:2].sum(), 0):
                mean, std = 1.0, 0.0
            else:
                mean, std = slowdown_stats(belief)
            data["travel_time"] = float(
                data["travel_time"] * (mean + risk_aversion * std)
                + belief[2] * BLOCK_PENALTY_S
            )
        return CampusGraph(
            graph,
            name=self.campus.name,
            walking_speed_mps=self.campus.walking_speed_mps,
        )

    def find_route(self, start, goals=None, *, risk_aversion=0.0) -> RouteResult:
        """The existing A*, run on expected (and risk-adjusted) times."""
        return find_route(self.planning_campus(risk_aversion), start, goals)

    def open_probability(self, path: list[str]) -> float:
        """Chance the path is usable."""
        factors: list[float] = []
        for u, v in itertools.pairwise(path):
            if self.campus.is_blocked(u, v):
                return 0.0
            factors.append(1.0 - float(self.belief(u, v)[2]))
        return float(np.prod(factors)) if factors else 1.0

    def simulate(self, path: list[str], trials: int = 10_000, seed: int = 0) -> dict:
        """Sample possible corridor conditions and walk the path in each one."""
        rng = np.random.default_rng(seed)
        times = np.zeros(trials)
        is_open = np.ones(trials, dtype=bool)
        for u, v in itertools.pairwise(path):
            edge = self.campus.edge_data(u, v)
            states = rng.choice(3, size=trials, p=self.belief(u, v))
            is_open &= (states != 2) & (not edge["blocked"])
            times += edge["travel_time"] * np.where(
                states == 1, SLOWDOWN[1], SLOWDOWN[0]
            )
        good = times[is_open]
        return {
            "open_fraction": float(is_open.mean()),
            "mean_time": float(good.mean()) if good.size else None,
            "p95_time": float(np.percentile(good, 95)) if good.size else None,
        }
