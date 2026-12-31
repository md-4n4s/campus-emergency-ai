"""User settings: capacities, group sizes, extra exits and corridor conditions."""

from __future__ import annotations

from src.campus_evac.environment import load_campus
from src.campus_evac.planning.csp_allocator import SAMPLE_GROUPS, StudentGroup


def defaults() -> dict:
    campus = load_campus()
    nodes = campus.G.nodes
    sizes = {g.building: g.size for g in SAMPLE_GROUPS}
    return {
        "buildings": {
            b: (nodes[b]["capacity"], sizes.get(b, 0)) for b in campus.buildings()
        },
        "exits": {
            e: nodes[e]["capacity"] for e in campus.exits() + campus.assembly_points()
        },
        "corridors": {
            tuple(sorted((u, v))): d["capacity"]
            for u, v, d in campus.G.edges(data=True)
        },
        "extra_exits": [],
    }


def build(settings: dict):
    """Return (campus, groups) for one simulation run."""
    campus = load_campus()
    for building, (capacity, students) in settings["buildings"].items():
        if not 0 <= students <= capacity:
            raise ValueError(f"{building}: students must be between 0 and {capacity}")
        campus.G.nodes[building]["capacity"] = int(capacity)
    for node, capacity in settings["exits"].items():
        campus.G.nodes[node]["capacity"] = int(capacity)
    for (u, v), capacity in settings["corridors"].items():
        if capacity < 1:
            raise ValueError(
                f"{u} - {v}: capacity must be at least 1 (use Blocked to close it)"
            )
        campus.G.edges[u, v]["capacity"] = int(capacity)
    for node in settings["extra_exits"]:
        campus.G.nodes[node]["type"] = "exit"  # assembly point now accepts groups
    ids = {g.building: g.group_id for g in SAMPLE_GROUPS}
    groups = [
        StudentGroup(ids.get(b, b), b, int(students))
        for b, (_, students) in settings["buildings"].items()
        if students
    ]
    if not groups:
        raise ValueError("Put students in at least one building")
    return campus, tuple(sorted(groups, key=lambda g: g.group_id))


def apply_conditions(sim, wanted: dict) -> int:
    """wanted: {(u, v): (blocked, smoke, other_people)}. Returns corridors changed."""
    changed = 0
    for (u, v), (blocked, smoke, people) in wanted.items():
        key = frozenset((u, v))
        now = (sim.campus.is_blocked(u, v), key in sim.smoky, sim.crowd.get(key, 0))
        if (blocked, smoke, people) == now:
            continue
        changed += 1
        if (now[0] and not blocked) or (now[1] and not smoke):
            sim.apply("clear", u, v)
            now = (False, False, now[2])
        if smoke and not now[1]:
            sim.apply("smoke", u, v)
        if blocked and not now[0]:
            sim.apply("block", u, v)
        if people != now[2]:
            sim.set_crowd(u, v, int(people))
    return changed
