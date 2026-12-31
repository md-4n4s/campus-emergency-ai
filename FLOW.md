# Flow of one run

1. `environment` loads the campus JSON.
2. `UncertaintyModel` starts with the same prior for every corridor.
3. `planning.allocate_exits`: A* prices every group/exit pair; CP-SAT places the
   most students, then minimises total cost.
4. `simulation.engine` starts a SimPy process per group, plus the hazard agent.
5. Each group asks for corridor space, queues if needed, walks, and repeats.
6. A hazard event updates the true campus and the beliefs.
7. The coordinator receives a new probability-adjusted view: it repairs blocked
   routes, retries stranded groups, and changes a route if at least 10% cheaper.
8. Metrics are collected; `viz` and `evaluation` read them.

## Planner comparison

All planners share the movement engine: smoke, crowding, corridor capacity,
blockages and exit capacity. Only route decisions differ.

- AI system: uses reports, crowding and exit capacity, and replans.
- Shortest path: nearest open exit by metres; replans only when blocked.
- Fixed route: nearest exit by metres on the pre-emergency campus; never replans.

```mermaid
flowchart LR
  JSON --> Campus --> Allocator --> Coordinator --> Groups --> Metrics
  Hazards --> Campus
  Hazards --> Beliefs --> Coordinator
  Metrics --> Dashboard
  Metrics --> Experiments
```
