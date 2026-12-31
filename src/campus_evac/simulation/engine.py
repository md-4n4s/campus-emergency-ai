"""Movement rules:
- Each corridor holds a limited number of students; groups queue for space.
- A group bigger than the corridor files through in several turns (slower).
- Other people in the corridor and real smoke slow walking down.
- A group already inside a corridor finishes it, even if it gets blocked.
- An exit admits at most capacity x waves students; a group that no longer
  fits is turned away. Groups are never split.
"""

from __future__ import annotations

import math

import simpy

from src.campus_evac.agents.coordinator_agent import CoordinatorAgent
from src.campus_evac.agents.evacuee_agent import EvacueeAgent, Status
from src.campus_evac.agents.hazard_agent import HazardAgent
from src.campus_evac.environment import load_campus
from src.campus_evac.environment.hazards import HazardEvent
from src.campus_evac.planning.costs import edge_cost
from src.campus_evac.reasoning.probabilistic import SLOWDOWN, UncertaintyModel
from src.campus_evac.simulation.metrics import GroupResult, SimResult

MIN_GAIN = 0.10  # only change route if it is at least 10% cheaper


class SimCoordinator(CoordinatorAgent):
    """Coordinator that also reacts to smoke, not only blockages."""

    def update(self, view) -> None:
        self.campus = view  # probability-adjusted copy of the campus
        self.replan()  # blocked routes and stranded groups
        for agent in self.agents:
            if agent.status not in (Status.WAITING, Status.MOVING):
                continue
            current = sum(
                edge_cost(view.G.edges[u, v])
                for u, v in zip(agent.path, agent.path[1:])
            )
            load = self.exit_load()
            load[agent.exit_id] -= agent.group.size
            options = []
            for exit_id, limit in self.capacity.items():
                if load[exit_id] + agent.group.size <= limit:
                    route = agent.plan(view, exit_id)
                    if route.found:
                        options.append((route.cost, exit_id, route.path))
            if options:
                cost, exit_id, path = min(options)
                if cost < current * (1 - MIN_GAIN) and path != agent.path:
                    self._give(agent, exit_id, path)


class Simulation:
    def __init__(self, scenario, *, campus=None) -> None:
        self.scenario = scenario
        self.campus = campus or load_campus()  # the true conditions
        self.model = UncertaintyModel(self.campus)  # what is believed
        self.env = simpy.Environment()
        self.smoky: set[frozenset[str]] = set()
        self.changed = self.env.event()
        self.crowd: dict[frozenset, int] = {}  # bystanders holding space
        self.loads: list[float] = []

        self.corridors, self.peak = {}, {}
        for u, v, data in self.campus.G.edges(data=True):
            key = frozenset((u, v))
            self.corridors[key] = simpy.Container(
                self.env, capacity=data["capacity"], init=data["capacity"]
            )
            self.peak[key] = 0
        self.admitted: dict[str, int] = {}
        self._apply_initial()

        self.coordinator = self._make_coordinator()
        self.results = {
            a.agent_id: GroupResult(a.agent_id, a.group.size)
            for a in self.coordinator.agents
        }

    def _apply_initial(self) -> None:
        """Set up conditions present at 0 s, before anybody plans or moves."""
        initial = self.scenario.initial
        for key in sorted(initial.smoky, key=sorted):
            self.smoky.add(key)
            self.model.observe(*sorted(key), "smoke")
        for key in sorted(initial.blocked, key=sorted):
            self.campus.set_blocked(*sorted(key), True)
            self.model.observe(*sorted(key), "obstruction")
        for key, people in initial.crowd:
            people = min(people, self.corridors[key].capacity)
            if people:
                self.corridors[key].get(people)
                self.crowd[key] = people
                self._occupancy(key, *sorted(key))

    def run(self, max_time: float = 3600) -> SimResult:
        hazards = HazardAgent(list(self.scenario.events))
        self.env.process(hazards.process(self.env, self._on_hazard))
        for agent in self.coordinator.agents:
            self.env.process(self._walk(agent))
        self.env.run(until=max_time)

        for agent in self.coordinator.agents:
            result = self.results[agent.agent_id]
            result.exit_id, result.replans = agent.exit_id, agent.replans
            result.route = list(result.route or [agent.group.building])
        peak = {"-".join(sorted(k)): n for k, n in self.peak.items() if n}
        return SimResult(
            self.scenario.name,
            list(self.results.values()),
            self.coordinator.log,
            peak,
            self.coordinator.capacity,
            float(sum(self.loads) / len(self.loads)) if self.loads else 0.0,
        )

    def _make_coordinator(self):
        return SimCoordinator(
            self._view(), list(self.scenario.groups), waves=self.scenario.waves
        )

    def _view(self):
        return self.model.planning_campus(self.scenario.risk_aversion)

    def _on_hazard(self, event: HazardEvent) -> None:
        key = frozenset((event.u, event.v))
        self.coordinator.time = round(self.env.now, 1)
        self.coordinator._note(
            f"HAZARD {event.kind} on {event.u}-{event.v}; agents notified"
        )
        if event.kind == "smoke":
            self.smoky.add(key)
            self.model.observe(event.u, event.v, "smoke")
        elif event.kind == "block":
            self.campus.set_blocked(event.u, event.v, True)
            self.model.observe(event.u, event.v, "obstruction")
        else:  # clear: the corridor is safe again, forget old reports
            self.campus.set_blocked(event.u, event.v, False)
            self.smoky.discard(key)
            self.model.reports.pop(key, None)
        self.coordinator.update(self._view())
        old, self.changed = self.changed, self.env.event()
        old.succeed()  # wake groups that are queuing or stranded

    def _walk(self, agent: EvacueeAgent):
        """SimPy process for one group."""
        result = self.results[agent.agent_id]
        result.route = [agent.location]
        while agent.status is not Status.ARRIVED:
            if agent.status is Status.STRANDED:
                asked = self.env.now
                yield self.changed
                result.queue_time += self.env.now - asked
                continue

            u, v = agent.path[0], agent.path[1]
            key = frozenset((u, v))
            corridor = self.corridors[key]
            space = min(agent.group.size, corridor.capacity - self.crowd.get(key, 0))
            if space <= 0:  # bystanders fill the whole corridor
                asked = self.env.now
                yield self.changed
                result.queue_time += self.env.now - asked
                continue

            asked = self.env.now
            request = corridor.get(space)
            yield request | self.changed
            result.queue_time += self.env.now - asked
            if not request.triggered:
                request.cancel()
                continue
            if agent.path[:2] != [u, v] or self.campus.is_blocked(u, v):
                yield corridor.put(space)  # route changed while queuing
                if agent.path[:2] == [u, v]:
                    asked = self.env.now
                    yield self.changed
                    result.queue_time += self.env.now - asked
                continue

            others = corridor.capacity - corridor.level - space
            self._occupancy(key, u, v)
            distance = self.campus.edge_data(u, v)["distance"]
            seconds = (
                distance
                / self.campus.walking_speed_mps
                * (1 + others / corridor.capacity)
                * (SLOWDOWN[1] if key in self.smoky else 1)
                * math.ceil(agent.group.size / space)
            )
            self.loads.append((others + space) / corridor.capacity)

            # Commit now, so any replanning starts from the far end.
            agent.move()
            yield self.env.timeout(float(seconds))
            yield corridor.put(space)
            self._occupancy(key, u, v)
            result.distance += distance
            result.route.append(v)

        exit_id = agent.exit_id
        used = self.admitted.get(exit_id, 0)
        if used + agent.group.size > self.coordinator.capacity[exit_id]:
            result.turned_away = True
            self.coordinator.time = round(self.env.now, 1)
            self.coordinator._note(f"{agent.agent_id} turned away: {exit_id} is full")
            return
        self.admitted[exit_id] = used + agent.group.size

        result.arrival_time = round(self.env.now, 1)
        self.coordinator.time = result.arrival_time
        self.coordinator._note(f"{agent.agent_id} arrived at {agent.location}")

    def _occupancy(self, key, u, v) -> None:
        corridor = self.corridors[key]
        used = int(corridor.capacity - corridor.level)
        self.peak[key] = max(self.peak[key], used)
        self.campus.set_congestion(u, v, used)


def run_simulation(scenario, **kwargs) -> SimResult:
    return Simulation(scenario, **kwargs).run()
