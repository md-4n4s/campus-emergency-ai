"""Changes to corridor conditions during an emergency."""

from __future__ import annotations

from dataclasses import dataclass

KINDS = ("smoke", "block", "clear")


@dataclass(frozen=True)
class HazardEvent:
    time: float  # seconds after the alarm
    kind: str
    u: str
    v: str

    def __post_init__(self) -> None:
        if self.kind not in KINDS or self.time < 0:
            raise ValueError(f"Bad hazard event: {self}")
