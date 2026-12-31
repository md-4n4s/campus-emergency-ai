# Design decisions

| Decision | Reason | Cost |
| --- | --- | --- |
| One small synthetic graph in JSON | Easy to inspect and test | Not a real campus |
| CP-SAT picks exits, A* picks routes | Small model, fast solve | Corridor crowding is not part of the optimisation |
| Groups are never split | Matches "one agent per group" | Capacity can go unused |
| Lexicographic objective: students first, then cost | Never trades a person for a shorter walk | Two solver runs |
| Straight-line A* heuristic | Simple; admissible with the default weights | Weak guidance |
| Three-state Bayes per corridor | Explainable by hand | No spatial correlation |
| One coordinator owns all exit changes | Prevents two agents claiming one place | Central point of control |
| Agents react at junctions | Simple and consistent | Cannot turn back mid-corridor |
| Exit capacity counted per wave | Lets 82 students use 70 places per wave | Waves are not timed |
| Baselines share the engine | Fair comparison | They inherit its simplifications |
| 10% gain before switching route | Avoids constant switching | May miss small improvements |
