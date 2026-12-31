from __future__ import annotations

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

from src.campus_evac.environment import load_campus
from src.campus_evac.evaluation.baselines import PLANNERS
from src.campus_evac.simulation.scenarios import SCENARIOS, Scenario, random_scenario

OUT = Path(__file__).resolve().parents[3] / "results"
METRICS = {
    "time_s": "Evacuation time (s)",
    "wait_s": "Average waiting time per group (s)",
    "load_pct": "Average fill on corridor entry (%)",
    "success_pct": "Students evacuated (%)",
    "turned_away": "Students turned away at full exits",
    "over_capacity": "Students admitted over exit capacity",
}


def measure(simulation) -> dict:
    """Run one simulation and return its metrics."""
    result = simulation.run()
    done = [g for g in result.groups if g.arrival_time is not None]
    used = {
        e: sum(g.size for g in done if g.exit_id == e) for e in result.exit_capacity
    }
    waited = sum(g.queue_time for g in result.groups) / len(result.groups)
    return {
        "time_s": result.completion_time,  # None if somebody never got out
        "wait_s": round(waited, 2) if result.complete else None,
        "load_pct": round(100 * result.mean_load, 1) if simulation.loads else None,
        "success_pct": round(100 * result.evacuated / result.total_students, 1),
        "turned_away": sum(g.size for g in result.groups if g.turned_away),
        "over_capacity": sum(
            max(0, used[e] - c) for e, c in result.exit_capacity.items()
        ),
        "groups_done": len(done),
    }


def compare(scenario, make_campus=load_campus) -> list[dict]:
    """Run every planner on the same scenario, each with its own campus copy."""
    return [
        {"planner": name, **measure(cls(scenario, campus=make_campus()))}
        for name, cls in PLANNERS.items()
    ]


def run(scenarios) -> list[dict]:
    return [{"scenario": s.name, **row} for s in scenarios for row in compare(s)]


def summarise(rows: list[dict]) -> list[dict]:
    """Averages per planner. Each metric uses only the scenarios where every
    planner has a value, so time and waiting time stay paired."""
    summary = []
    for name in PLANNERS:
        mine = [r for r in rows if r["planner"] == name]
        row = {
            "planner": name,
            "scenarios": len(mine),
            "fully_evacuated": sum(r["time_s"] is not None for r in mine),
        }
        for key in METRICS:
            values = [r[key] for r in mine if r[key] is not None]
            row[key] = round(sum(values) / len(values), 2) if values else None
        summary.append(row)
    return summary


def _save(path: Path, rows: list[dict]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main() -> None:  # writes CSV files and charts to results/
    OUT.mkdir(exist_ok=True)
    cases = [*SCENARIOS.values(), Scenario("one_wave", waves=1)]
    named = run(cases)
    randoms = run(random_scenario(seed) for seed in range(100))
    _save(OUT / "named_scenarios.csv", named)
    _save(OUT / "random_scenarios.csv", randoms)
    summary = summarise(randoms)
    _save(OUT / "random_summary.csv", summary)

    colors = ["#0B6E4F", "#33658A", "#F29E4C"]
    fig, axes = plt.subplots(len(METRICS), 1, figsize=(9, 20))
    for ax, (key, title) in zip(axes, METRICS.items()):
        for i, name in enumerate(PLANNERS):
            values = [r[key] for r in named if r["planner"] == name]
            xs = [j + (i - 1) * 0.27 for j in range(len(values))]
            ax.bar(xs, [v or 0 for v in values], 0.27, label=name, color=colors[i])
            for x, v in zip(xs, values):
                ax.text(
                    x,
                    v or 0,
                    "n/a" if v is None else f"{v:g}",
                    ha="center",
                    va="bottom",
                    fontsize=7,
                )
        ax.set_xticks(range(len(cases)), [c.name for c in cases])
        ax.set_title(title)
        ax.margins(y=0.15)
    axes[0].legend()
    fig.tight_layout()
    fig.savefig(OUT / "named_scenarios.png", dpi=130)
    plt.close(fig)

    fig, axes = plt.subplots(1, len(METRICS), figsize=(23, 4))
    for ax, (key, title) in zip(axes, METRICS.items()):
        bars = ax.bar(
            [r["planner"] for r in summary],
            [r[key] or 0 for r in summary],
            color=colors,
        )
        ax.bar_label(
            bars,
            labels=["n/a" if r[key] is None else f"{r[key]:g}" for r in summary],
            fontsize=8,
        )
        ax.set_title(title, fontsize=10)
        ax.tick_params(axis="x", labelsize=8, rotation=20)
        ax.margins(y=0.15)
    fig.suptitle(
        "Averages over 100 random scenarios (time and wait: only those all finished)"
    )
    fig.tight_layout()
    fig.savefig(OUT / "random_summary.png", dpi=130)
    plt.close(fig)

    for row in named + summary:
        print(row)


if __name__ == "__main__":
    main()
