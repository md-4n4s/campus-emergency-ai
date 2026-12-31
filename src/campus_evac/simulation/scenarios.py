"""Reproducible sample emergencies."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from src.campus_evac.environment import load_campus
from src.campus_evac.environment.hazards import HazardEvent
from src.campus_evac.planning.csp_allocator import SAMPLE_GROUPS, StudentGroup


@dataclass(frozen=True)
class Conditions:
    """Corridor conditions already in place at 0 s. Immutable, so safe to share."""

    blocked: frozenset[frozenset[str]] = frozenset()
    smoky: frozenset[frozenset[str]] = frozenset()
    crowd: tuple[tuple[frozenset[str], int], ...] = ()  # (corridor, other people)


@dataclass(frozen=True)
class Scenario:
    name: str
    events: tuple[HazardEvent, ...] = ()
    groups: tuple[StudentGroup, ...] = tuple(SAMPLE_GROUPS)
    waves: int = 2
    risk_aversion: float = 1.0
    initial: Conditions = Conditions()


SCENARIOS = {
    "calm": Scenario("calm"),
    "blocked_exit": Scenario("blocked_exit", (HazardEvent(10, "block", "J_N", "E_N"),)),
    "smoke": Scenario(
        "smoke",
        (
            HazardEvent(0, "smoke", "SPT", "E_E"),
            HazardEvent(8, "smoke", "J_N", "E_N"),
        ),
    ),
    "fire": Scenario(
        "fire",
        (
            HazardEvent(5, "smoke", "J_N", "E_N"),
            HazardEvent(10, "block", "J_N", "E_N"),
            HazardEvent(12, "block", "J_E", "E_E"),
            HazardEvent(60, "clear", "J_E", "E_E"),
        ),
    ),
}


def random_scenario(seed: int, n_events: int = 4) -> Scenario:
    """The same seed always gives the same hazards."""
    rng = np.random.default_rng(seed)
    edges = sorted(tuple(sorted(e)) for e in load_campus().G.edges)
    picks = rng.choice(len(edges), size=n_events, replace=False)
    events = tuple(
        HazardEvent(
            float(rng.integers(1, 40)), str(rng.choice(["smoke", "block"])), *edges[i]
        )
        for i in picks
    )
    return Scenario(f"random-{seed}", events)
