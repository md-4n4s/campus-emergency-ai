"""The HazardAgent releases hazard events at their scheduled times."""

from __future__ import annotations

from collections.abc import Callable

from src.campus_evac.agents.base_agent import BaseAgent
from src.campus_evac.environment.hazards import HazardEvent


class HazardAgent(BaseAgent):
    def __init__(self, events: list[HazardEvent]) -> None:
        super().__init__("hazard")
        self.events = sorted(events, key=lambda e: e.time)

    def process(self, env, on_event: Callable[[HazardEvent], None]):
        """SimPy process."""
        for event in self.events:
            yield env.timeout(event.time - env.now)
            on_event(event)
