# Multi-Agent Intelligent Campus Emergency Evacuation Simulator

Simulates students leaving a synthetic campus (20 places, 29 corridors) while
agents choose exits and routes and react to blockages and smoke.

## Install (Python 3.10+)

```powershell
python -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
```
On macOS/Linux activate with `source .venv/bin/activate`.

## Run (from the project folder)

```powershell
python -m streamlit run app.py
python -m src.campus_evac.simulation fire
python -m src.campus_evac.simulation random --seed 7
python -m src.campus_evac.evaluation.experiments
python -m pytest -q
```
Other demos: `python -m src.campus_evac.` followed by `environment`, `planning`,
`planning.csp_allocator`, `agents` or `reasoning`.

## Architecture

| Package (`src/campus_evac/`) | Job |
| --- | --- |
| `environment` | NetworkX campus graph from `data/campus_graph.json`, hazard events |
| `planning` | A*, Dijkstra, CP-SAT exit allocation |
| `reasoning` | Bayesian belief per corridor (NumPy) |
| `agents` | Coordinator, evacuee and hazard agents |
| `simulation` | SimPy engine, scenarios, metrics |
| `evaluation` | Baselines and experiments |
| `viz` | Live simulation, settings and Plotly figures used by `app.py` |

## Features

- Capacity-aware exit allocation; A* routing that avoids blocked corridors.
- Smoke and blockage reports, automatic replanning, corridor queuing.
- Dashboard: overview, map, agent monitoring, performance, start/pause/step/reset,
  corridor conditions, editable capacities, assembly points as extra exits,
  planner comparison.
- Scenarios: `calm`, `blocked_exit`, `smoke`, `fire`, seeded random.

## Results

Measured with the default campus, 9 groups (82 students), 2 waves per exit.
Evacuation time in seconds:

| Scenario | AI system | Shortest path | Fixed route |
| --- | --- | --- | --- |
| calm | 41.4 | 41.4 | 41.4 |
| blocked_exit | 114.3 | 111.4 | not completed (85.4%) |
| smoke | 41.4 | 57.1 | 57.1 |
| fire | 111.4 | 142.9 | not completed (85.4%) |
| one wave | not completed (80.5%) | 41.4, 20 over capacity | 41.4, 20 over capacity |

Over 100 random scenarios:

| Planner | Fully evacuated | Students evacuated | Mean time* | Mean wait |
| --- | --- | --- |------------|-----------|
| AI system | 100 | 100% | 47.43 s    | 2.75 s    |
| Shortest path | 100 | 100% | 48.37 s    | 2.78 s    |
| Fixed route | 89 | 98.51% | 43.83 s    | 2.76 s    |

**Reading the results:** the AI system is clearly faster in `smoke` and `fire`.
It is slightly slower in `blocked_exit` (its cost function picked a route 2 m
longer). 

Charts and CSV files are written to `results/`.

## Limitations

- All campus data, sensor accuracy and penalties are assumed, not measured.
- A group moves as one unit and finishes a corridor it has already entered.
- Exit capacity limits assignments; queuing at the exit door is not timed.
- Waves are not separated in time.
- Replanning adjusts groups one at a time; it does not re-run the full CP-SAT.
- Corridor reports are independent; smoke does not spread.
- New buildings or exits are added by editing the JSON, not in the dashboard.
