from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class GroupResult:
    group_id: str
    size: int
    exit_id: str | None = None
    arrival_time: float | None = None
    queue_time: float = 0.0  # seconds spent waiting to enter corridors
    distance: float = 0.0
    replans: int = 0
    turned_away: bool = False  # reached an exit that was already full
    route: list[str] = field(default_factory=list)


@dataclass
class SimResult:
    scenario: str
    groups: list[GroupResult]
    log: list[str]
    peak_occupancy: dict[str, int]
    exit_capacity: dict[str, int]
    mean_load: float = 0.0  # average corridor fill when a group entered

    @property
    def total_students(self) -> int:
        return sum(g.size for g in self.groups)

    @property
    def evacuated(self) -> int:
        return sum(g.size for g in self.groups if g.arrival_time is not None)

    @property
    def complete(self) -> bool:
        return self.evacuated == self.total_students

    @property
    def completion_time(self) -> float | None:
        """Seconds until the last group is out; None if someone never gets out."""
        return max(g.arrival_time for g in self.groups) if self.complete else None

    def timeline(self) -> list[tuple[float, int]]:
        """(time, students evacuated so far), for charts."""
        total, points = 0, [(0.0, 0)]
        done = [g for g in self.groups if g.arrival_time is not None]
        for g in sorted(done, key=lambda g: g.arrival_time):
            total += g.size
            points.append((g.arrival_time, total))
        return points

    def to_text(self) -> str:
        lines = [
            f"SCENARIO: {self.scenario}",
            *self.log,
            "",
            "group  students  exit  arrived(s)  queued(s)  metres  replans",
        ]
        for g in self.groups:
            arrived = "never" if g.arrival_time is None else f"{g.arrival_time:.1f}"
            lines.append(
                f"{g.group_id:<6} {g.size:<9} {g.exit_id or '-':<5} {arrived:<11} "
                f"{g.queue_time:<10.1f} {g.distance:<7.0f} {g.replans}"
            )
        lines.append(f"\nEvacuated: {self.evacuated}/{self.total_students}")
        time = self.completion_time
        lines.append(
            "Completion time: " + ("not completed" if time is None else f"{time:.1f} s")
        )
        return "\n".join(lines)
