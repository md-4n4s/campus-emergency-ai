"""Run without a frontend:

python -m src.campus_evac.simulation fire
python -m src.campus_evac.simulation random --seed 7
"""

import argparse

from src.campus_evac.simulation.engine import run_simulation
from src.campus_evac.simulation.scenarios import SCENARIOS, random_scenario

parser = argparse.ArgumentParser()
parser.add_argument(
    "scenario", nargs="?", default="fire", choices=[*SCENARIOS, "random"]
)
parser.add_argument("--seed", type=int, default=0)
args = parser.parse_args()

scenario = (
    random_scenario(args.seed)
    if args.scenario == "random"
    else SCENARIOS[args.scenario]
)
print(run_simulation(scenario).to_text())
