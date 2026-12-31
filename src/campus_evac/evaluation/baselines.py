"""Two simple planners to compare against. Movement rules are identical."""

from __future__ import annotations

from src.campus_evac.agents.evacuee_agent import EvacueeAgent, Status
from src.campus_evac.environment.campus_graph import CampusGraph
from src.campus_evac.planning.costs import CostWeights
from src.campus_evac.planning.dijkstra import dijkstra_search
from src.campus_evac.simulation.engine import SimCoordinator, Simulation

DISTANCE_ONLY = CostWeights(distance=1.0, travel_time=0.0, congestion=0.0)


class ShortestPathCoordinator(SimCoordinator):
    """Every group takes the nearest exit by metres. Ignores capacity,
    crowding and smoke. Replans only when its route is blocked."""

    def __init__(self, campus, groups, waves) -> None:
        super().__init__(campus, groups, waves=waves)
        self.agent_id = "baseline"
        self.time, self.log = 0, []
        self.agents = [EvacueeAgent(g) for g in groups]
        self.capacity = {
            e: campus.G.nodes[e]["capacity"] * waves for e in campus.exits()
        }
        for agent in self.agents:
            self._route(agent)

    def _route(self, agent) -> None:
        found = dijkstra_search(self.campus, agent.location, weights=DISTANCE_ONLY)
        if found.found:
            agent.follow(found.destination, found.path)
        else:
            agent.strand()

    def update(self, view) -> None:
        self.campus = view
        for agent in self.agents:
            if agent.status is Status.STRANDED:
                self._route(agent)
            elif agent.status is not Status.ARRIVED and agent.route_is_blocked(view):
                self._route(agent)
                agent.replans += 1


class FixedRouteCoordinator(ShortestPathCoordinator):
    """A printed evacuation plan: routes never change. Blocked means wait."""

    def update(self, view) -> None:
        self.campus = view


class ShortestPathSimulation(Simulation):
    coordinator_class = ShortestPathCoordinator

    def _make_coordinator(self):
        return self.coordinator_class(
            self.campus, list(self.scenario.groups), self.scenario.waves
        )

    def _view(self):
        return self.campus  # no probabilities


class FixedRouteSimulation(ShortestPathSimulation):
    coordinator_class = FixedRouteCoordinator

    def _make_coordinator(self):
        plan = CampusGraph(
            self.campus.G.copy(), walking_speed_mps=self.campus.walking_speed_mps
        )
        for key in self.scenario.initial.blocked:
            plan.set_blocked(*key, False)
        coordinator = self.coordinator_class(
            plan, list(self.scenario.groups), self.scenario.waves
        )
        coordinator.campus = self.campus
        return coordinator


PLANNERS = {
    "AI system": Simulation,
    "Shortest path": ShortestPathSimulation,
    "Fixed route": FixedRouteSimulation,
}
