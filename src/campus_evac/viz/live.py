from __future__ import annotations

import math
from dataclasses import replace

from src.campus_evac.agents.evacuee_agent import Status
from src.campus_evac.agents.hazard_agent import HazardAgent
from src.campus_evac.environment.hazards import HazardEvent
from src.campus_evac.simulation.engine import Simulation
from src.campus_evac.simulation.scenarios import Conditions, Scenario


class LiveSimulation(Simulation):
    def __init__(self, scenario, *, campus=None) -> None:
        super().__init__(scenario, campus=campus)
        hazards = HazardAgent(list(scenario.events))
        self.env.process(hazards.process(self.env, self._on_hazard))
        for agent in self.coordinator.agents:
            self.env.process(self._walk(agent))
        self.history = [(0.0, 0, 0)]  # time, evacuated, people in corridors
        self.manual: dict[frozenset, tuple[bool, bool, float]] = {}  # user changes

    # ---- time ---------------------------------------------------------
    def advance(self, seconds: int) -> None:
        for _ in range(seconds):
            if self.finished:
                return
            self.env.run(until=self.env.now + 1)
            inside = sum(c.capacity - c.level for c in self.corridors.values())
            self.history.append((self.env.now, self.evacuated, int(inside)))

    @property
    def evacuated(self) -> int:
        return sum(r.size for r in self.results.values() if r.arrival_time is not None)

    @property
    def finished(self) -> bool:
        return all(r.arrival_time is not None for r in self.results.values())

    @property
    def stuck(self) -> bool:
        """Nobody can move until the user changes something."""
        return not self.finished and self.env.peek() == math.inf

    # ---- controls -----------------------------------------------------
    def apply(self, kind: str, u: str, v: str) -> None:
        """kind is 'block', 'smoke' or 'clear'."""
        self._on_hazard(HazardEvent(self.env.now, kind, u, v))
        key = frozenset((u, v))
        self.manual[key] = (
            self.campus.is_blocked(u, v),
            key in self.smoky,
            self.env.now,
        )

    def set_crowd(self, u: str, v: str, people: int) -> int:
        """Put other people in a corridor. Returns how many actually fit."""
        key = frozenset((u, v))
        corridor, now = self.corridors[key], self.crowd.get(key, 0)
        change = people - now
        if change > 0:
            change = min(change, int(corridor.level))
            if change:
                request = corridor.get(change)
                if not request.triggered:  # groups are already queuing
                    request.cancel()
                    change = 0
        elif change < 0:
            corridor.put(-change)
        self.crowd[key] = now + change
        self._occupancy(key, u, v)
        self.replan()
        return self.crowd[key]

    def comparison_scenario(self) -> Scenario:
        """A fresh 0 s scenario holding the user's corridor changes.

        Manual changes apply from 0 s. Scheduled scenario events still happen
        at their own times, except ones the user has since overridden. No
        positions, progress or elapsed time are carried over.
        """
        events = tuple(
            e
            for e in self.scenario.events
            if (key := frozenset((e.u, e.v))) not in self.manual
            or e.time >= self.manual[key][2]
        )
        initial = Conditions(
            blocked=frozenset(k for k, state in self.manual.items() if state[0]),
            smoky=frozenset(k for k, state in self.manual.items() if state[1]),
            crowd=tuple(
                sorted(
                    ((k, n) for k, n in self.crowd.items() if n),
                    key=lambda item: sorted(item[0]),
                )
            ),
        )
        return replace(self.scenario, events=events, initial=initial)

    def replan(self) -> int:
        """Replan on current conditions. Returns the number of route changes."""
        before = sum(a.replans for a in self.coordinator.agents)
        self.coordinator.time = round(self.env.now, 1)
        self.coordinator.update(self._view())
        old, self.changed = self.changed, self.env.event()
        old.succeed()
        return sum(a.replans for a in self.coordinator.agents) - before

    # ---- what the UI shows ---------------------------------------------
    def agent_rows(self) -> list[dict]:
        rows = []
        for agent in self.coordinator.agents:
            result = self.results[agent.agent_id]
            last = result.route[-1] if result.route else agent.group.building
            walking = result.arrival_time is None and last != agent.location
            if result.arrival_time is not None:
                status = "arrived"
            elif walking:
                status = "walking"
            elif result.turned_away:
                status = "turned away"
            elif agent.status is Status.STRANDED:
                status = "stranded"
            else:
                status = "waiting"
            ahead = ([last] if walking else []) + (
                agent.path if result.arrival_time is None else []
            )
            rows.append(
                {
                    "id": agent.agent_id,
                    "students": agent.group.size,
                    "from": last,
                    "to": agent.location if walking else None,
                    "status": status,
                    "exit": agent.exit_id,
                    "route": ahead,
                    "waited": result.queue_time,
                    "arrived": result.arrival_time,
                    "replans": agent.replans,
                }
            )
        return rows
