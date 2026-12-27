"""The Coordinator is the only agent that hands out exits.

Because every exit change goes through it, two agents can never claim the
same capacity.
"""

from __future__ import annotations

from collections.abc import Callable

from src.campus_evac.agents.base_agent import BaseAgent
from src.campus_evac.agents.evacuee_agent import EvacueeAgent, Status
from src.campus_evac.environment.campus_graph import CampusGraph
from src.campus_evac.planning.csp_allocator import StudentGroup, allocate_exits


class CoordinatorAgent(BaseAgent):
    def __init__(
        self, campus: CampusGraph, groups: list[StudentGroup], *, waves: int = 1
    ) -> None:
        super().__init__("coordinator")
        self.campus = campus
        self.agents = [EvacueeAgent(group) for group in groups]
        self.time = 0
        self.log: list[str] = []

        report = allocate_exits(campus, groups, waves=waves)
        self.capacity = report.exit_capacity
        by_id = {a.agent_id: a for a in self.agents}
        for item in report.assignments:
            by_id[item.group.group_id].follow(item.exit_id, item.route)

    def exit_load(self) -> dict[str, int]:
        """Students holding a place at each exit (including those who left)."""
        load = {e: 0 for e in self.capacity}
        for agent in self.agents:
            if agent.exit_id:
                load[agent.exit_id] += agent.group.size
        return load

    def replan(self) -> None:
        """Repair blocked routes and retry stranded agents."""
        displaced = []
        for agent in self.agents:
            if agent.status is Status.ARRIVED:
                continue
            if agent.status is Status.STRANDED:
                displaced.append(agent)
            elif agent.route_is_blocked(self.campus):
                detour = agent.plan(self.campus, agent.exit_id)
                if detour.found:  # keep the reserved exit
                    self._give(agent, agent.exit_id, detour.path)
                else:
                    self._note(f"{agent.agent_id} lost its route to {agent.exit_id}")
                    agent.strand()
                    displaced.append(agent)

        # Largest groups first: they are the hardest to fit.
        for agent in sorted(displaced, key=lambda a: -a.group.size):
            load = self.exit_load()
            options = []
            for exit_id, limit in self.capacity.items():
                if load[exit_id] + agent.group.size > limit:
                    continue
                route = agent.plan(self.campus, exit_id)
                if route.found:
                    options.append((route.cost, exit_id, route.path))
            if options:
                _, exit_id, path = min(options)
                self._give(agent, exit_id, path)

    def step(self) -> bool:
        """One time step. Returns True if any agent moved."""
        self.time += 1
        self.replan()
        moved = False
        for agent in self.agents:
            if agent.status in (Status.WAITING, Status.MOVING):
                agent.move()
                moved = True
                if agent.status is Status.ARRIVED:
                    self._note(f"{agent.agent_id} arrived at {agent.exit_id}")
        return moved

    def run(
        self,
        max_steps: int = 100,
        before_step: Callable[[int, CampusGraph], None] | None = None,
    ) -> None:
        """Step until nobody can move. *before_step* can change the campus."""
        for _ in range(max_steps):
            if before_step:
                before_step(self.time + 1, self.campus)
            if not self.step():
                break

    def status_table(self) -> str:
        rows = ["agent  students  location  exit  status    progress  replans"]
        for a in self.agents:
            rows.append(
                f"{a.agent_id:<6} {a.group.size:<9} {a.location:<9} "
                f"{a.exit_id or '-':<5} {a.status.value:<9} "
                f"{a.progress:<9.0%} {a.replans}"
            )
        return "\n".join(rows)

    def _give(self, agent: EvacueeAgent, exit_id: str, path: list[str]) -> None:
        agent.follow(exit_id, path)
        agent.replans += 1
        self._note(f"{agent.agent_id} new route: {' > '.join(path)}")

    def _note(self, message: str) -> None:
        self.log.append(f"t={self.time}: {message}")
