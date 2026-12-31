import time

import streamlit as st

from src.campus_evac.evaluation.experiments import METRICS, compare
from src.campus_evac.simulation.scenarios import SCENARIOS, Scenario
from src.campus_evac.viz import plots
from src.campus_evac.viz import setup as config
from src.campus_evac.viz.live import LiveSimulation

st.set_page_config(page_title="Campus evacuation", layout="wide")
state = st.session_state
state.setdefault("settings", config.defaults())
state.setdefault("revision", 0)
ABOUT = {
    "calm": "No hazards. Use it as your normal case.",
    "blocked_exit": "At 10 s the corridor to the North Exit closes.",
    "smoke": "Smoke near the East Exit at 0 s and the North Exit at 8 s.",
    "fire": "North side smoke (5 s) then closed (10 s). East corridor closed "
    "from 12 s to 60 s.",
}


def table(rows, editable, key):
    """A full-height editable table: every row visible."""
    return st.data_editor(
        rows,
        key=f"{key}_{state.revision}",
        hide_index=True,
        width="stretch",
        height=38 + 35 * len(rows),
        disabled=[c for c in rows[0] if c not in editable],
    )


with st.sidebar:
    st.header("Simulation controls")
    name = st.selectbox("Scenario", list(SCENARIOS), key="scenario")
    st.caption(ABOUT[name])
    waves = st.slider("Waves per exit", 1, 3, 2, key="waves")
    risk = st.slider("Caution about smoke", 0.0, 3.0, 1.0, 0.5, key="risk")
    setup = (name, waves, risk, state.revision)
    start, pause = st.columns(2)
    step, finish = st.columns(2)
    reset = st.button("Reset simulation", key="reset", width="stretch")

if reset or state.get("setup") != setup:
    campus, groups = config.build(state.settings)
    state.sim = LiveSimulation(
        Scenario(
            name, SCENARIOS[name].events, groups=groups, waves=waves, risk_aversion=risk
        ),
        campus=campus,
    )
    state.setup, state.playing, state.message = setup, False, ""
sim = state.sim

if start.button("Start", key="start", type="primary", width="stretch"):
    state.playing = True
if pause.button("Pause", key="pause", width="stretch"):
    state.playing = False
if step.button("Step 5 s", key="step", width="stretch"):
    sim.advance(5)
if finish.button("Run to end", key="finish", width="stretch"):
    state.playing = False
    sim.advance(1800)

with st.sidebar:
    st.subheader("Change conditions")
    graph = sim.campus.G
    corridor = st.selectbox(
        "Corridor",
        sorted(tuple(sorted(e)) for e in graph.edges),
        key="corridor",
        format_func=lambda e: f"{graph.nodes[e[0]]['label']} to {graph.nodes[e[1]]['label']}",
    )
    u, v = corridor
    for column, label, kind in zip(
        st.columns(3), ["Block", "Smoke", "Clear"], ["block", "smoke", "clear"]
    ):
        if column.button(label, key=kind, width="stretch"):
            sim.apply(kind, u, v)
            state.message = f"{label} applied to {u} - {v}."
    capacity = graph.edges[u, v]["capacity"]
    people = st.slider(
        "Other people in this corridor", 0, capacity, 0, key=f"crowd_{u}_{v}"
    )
    if st.button("Change congestion", key="congest", width="stretch"):
        added = sim.set_crowd(u, v, people)
        state.message = f"{added} other people are now in {u} - {v}."
    if st.button("Trigger replanning", key="replan", width="stretch"):
        state.message = f"Replanning finished: {sim.replan()} route changes."

rows = sim.agent_rows()
total = sum(r["students"] for r in rows)
campus = sim.campus
open_exits = [
    e
    for e in campus.exits()
    if any(not campus.is_blocked(e, n) for n in campus.G.neighbors(e))
]

st.title("Campus emergency evacuation")
for column, (label, value) in zip(
    st.columns(5),
    [
        ("Time", f"{sim.env.now:.0f} s"),
        ("Total students", total),
        ("Active agents", sum(r["status"] != "arrived" for r in rows)),
        ("Available exits", f"{len(open_exits)} of {len(campus.exits())}"),
        ("Evacuated", f"{sim.evacuated} of {total}"),
    ],
):
    column.metric(label, value, border=True)
st.progress(sim.evacuated / total)
if state.message:
    st.info(state.message)
if sim.finished:
    st.success(
        f"Everyone is out. Last group arrived at "
        f"{max(r['arrived'] for r in rows):.1f} s."
    )
elif sim.stuck:
    state.playing = False
    st.error(
        "No group can move. Clear a corridor, remove other people, "
        "or raise exit capacity or waves."
    )

map_tab, agent_tab, perf_tab, cond_tab, setup_tab, compare_tab = st.tabs(
    [
        "Campus map",
        "Agents",
        "Performance",
        "Corridor conditions",
        "Capacities and exits",
        "Comparison",
    ]
)
with map_tab:
    ids = [r["id"] for r in rows]
    shown = st.multiselect("Show routes for", ids, default=ids, key="routes")
    st.plotly_chart(plots.campus_map(sim, shown), width="stretch")

with agent_tab:
    st.dataframe(
        [
            {
                "Agent": r["id"],
                "Students": r["students"],
                "Location": f"{r['from']} to {r['to']}" if r["to"] else r["from"],
                "Assigned exit": r["exit"] or "none",
                "Route ahead": (
                    " > ".join(r["route"]) if r["status"] != "arrived" else "done"
                ),
                "Status": r["status"],
                "Route changes": r["replans"],
            }
            for r in rows
        ],
        hide_index=True,
        width="stretch",
    )
    st.subheader("Event log")
    st.code("\n".join(sim.coordinator.log) or "No events yet.", language=None)

with perf_tab:
    done = [r for r in rows if r["arrived"] is not None]
    a, b, c = st.columns(3)
    a.metric(
        "Evacuation time",
        f"{max(r['arrived'] for r in done):.1f} s" if sim.finished else "in progress",
    )
    b.metric(
        "Average waiting time", f"{sum(r['waited'] for r in rows) / len(rows):.1f} s"
    )
    c.metric("Successful evacuations", f"{len(done)} of {len(rows)} groups")
    left, right = st.columns(2)
    left.plotly_chart(
        plots.line_chart(sim.history, 1, "Students evacuated"), width="stretch"
    )
    right.plotly_chart(
        plots.line_chart(sim.history, 2, "People in corridors"), width="stretch"
    )
    peaks = sorted(
        ((n, "-".join(sorted(k))) for k, n in sim.peak.items() if n), reverse=True
    )[:8]
    left.plotly_chart(
        plots.bar_chart(
            [p[1] for p in peaks],
            [p[0] for p in peaks],
            "Busiest corridors (peak people)",
        ),
        width="stretch",
    )
    right.plotly_chart(
        plots.bar_chart(ids, [r["waited"] for r in rows], "Waiting time by group (s)"),
        width="stretch",
    )


def label(node):
    return campus.G.nodes[node]["label"]


with cond_tab:
    st.caption("Changes apply immediately, without restarting the run.")
    pairs = sorted(state.settings["corridors"])
    edited = table(
        [
            {
                "Corridor": f"{label(u)} to {label(v)}",
                "Blocked": campus.is_blocked(u, v),
                "Smoke": frozenset((u, v)) in sim.smoky,
                "Other people": sim.crowd.get(frozenset((u, v)), 0),
                "Capacity": campus.G.edges[u, v]["capacity"],
            }
            for u, v in pairs
        ],
        ["Blocked", "Smoke", "Other people"],
        "conditions",
    )
    every = st.selectbox(
        "Or change every corridor",
        ["Use the table", "Clear all", "Smoke all", "Block all"],
        key="every",
    )
    if st.button("Apply conditions", key="apply_conditions", type="primary"):
        wanted = {}
        for (u, v), row in zip(pairs, edited):
            people = max(0, int(row["Other people"] or 0))
            wanted[u, v] = {
                "Use the table": (row["Blocked"], row["Smoke"], people),
                "Clear all": (False, False, 0),
                "Smoke all": (row["Blocked"], True, people),
                "Block all": (True, row["Smoke"], people),
            }[every]
        state.message = f"{config.apply_conditions(sim, wanted)} corridors updated."
        st.rerun()

with setup_tab:
    st.caption("Applying these restarts the simulation from 0 seconds.")
    default, current = config.defaults(), state.settings
    extra = st.multiselect(
        "Also use these assembly points as exits",
        sorted(n for n in default["exits"] if n.startswith("A_")),
        default=current["extra_exits"],
        format_func=label,
        key=f"extra_{state.revision}",
    )
    st.subheader("Buildings")
    buildings = table(
        [
            {
                "Building": label(b),
                "Default capacity": default["buildings"][b][0],
                "Capacity": cap,
                "Default students": default["buildings"][b][1],
                "Students": n,
            }
            for b, (cap, n) in current["buildings"].items()
        ],
        ["Capacity", "Students"],
        "buildings",
    )
    st.subheader("Exits and assembly points")
    exits = table(
        [
            {
                "Place": label(e),
                "Default capacity": default["exits"][e],
                "Capacity": cap,
            }
            for e, cap in current["exits"].items()
        ],
        ["Capacity"],
        "exits",
    )
    st.subheader("Corridors")
    everyone = st.number_input(
        "Set every corridor to this capacity (0 keeps the table)",
        0,
        500,
        0,
        key="all_capacity",
    )
    corridors = table(
        [
            {
                "Corridor": f"{label(u)} to {label(v)}",
                "Default capacity": default["corridors"][u, v],
                "Capacity": cap,
            }
            for (u, v), cap in current["corridors"].items()
        ],
        ["Capacity"],
        "corridors",
    )
    apply_col, restore_col = st.columns(2)
    if apply_col.button("Apply and restart", key="apply_setup", type="primary"):
        new = {
            "buildings": {
                b: (int(r["Capacity"] or 0), int(r["Students"] or 0))
                for b, r in zip(current["buildings"], buildings)
            },
            "exits": {
                e: int(r["Capacity"] or 0) for e, r in zip(current["exits"], exits)
            },
            "corridors": {
                c: int(everyone or r["Capacity"] or 0)
                for c, r in zip(current["corridors"], corridors)
            },
            "extra_exits": extra,
        }
        try:
            config.build(new)
        except ValueError as error:
            st.error(str(error))
        else:
            state.settings = new
            state.revision += 1
            st.rerun()
    if restore_col.button("Restore defaults", key="restore"):
        state.settings = config.defaults()
        state.revision += 1
        st.rerun()

with compare_tab:
    st.caption(
        "Restarts all three planners from 0 s with the original student locations, "
        "your capacities and waves, and the sidebar scenario. Your live changes "
        "(blocked corridors, smoke, clearing, other people) apply from 0 s. "
        "Scenario hazards happen at their scheduled times, unless you have since "
        "changed that corridor yourself. Progress so far is not copied."
    )
    if st.button("Compare planners", key="compare"):
        state.playing = False  # an auto-refresh would wipe the results
        same = sim.comparison_scenario()
        graph = sim.campus.G

        def names(keys):
            return (
                ", ".join(
                    sorted(
                        " to ".join(graph.nodes[n]["label"] for n in sorted(k))
                        for k in keys
                    )
                )
                or "none"
            )

        st.markdown(
            f"**Present at 0 s.** Blocked: {names(same.initial.blocked)}. "
            f"Smoke: {names(same.initial.smoky)}. Other people: "
            f"{sum(n for _, n in same.initial.crowd)}. "
            f"Scheduled hazard events: {len(same.events)}."
        )
        results = compare(same, lambda: config.build(state.settings)[0])
        st.dataframe(
            [
                {
                    "Planner": r["planner"],
                    **{title: r[k] for k, title in METRICS.items()},
                }
                for r in results
            ],
            hide_index=True,
            width="stretch",
        )
        st.caption(
            "An empty time or waiting time means some group never got out. "
            "An empty fill value means no group entered a corridor."
        )
        items = list(METRICS.items())
        for start_at in range(0, len(items), 3):
            for column, (key, title) in zip(
                st.columns(3), items[start_at : start_at + 3]
            ):
                column.plotly_chart(
                    plots.bar_chart(
                        [r["planner"] for r in results],
                        [r[key] for r in results],
                        title,
                    ),
                    width="stretch",
                )

if state.playing:
    if sim.finished:
        state.playing = False
    else:
        time.sleep(0.6)
        sim.advance(2)
        st.rerun()
