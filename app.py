import time

import streamlit as st

from src.campus_evac.simulation.scenarios import SCENARIOS, Scenario
from src.campus_evac.viz import plots
from src.campus_evac.viz.live import LiveSimulation

st.set_page_config(page_title="Campus evacuation", layout="wide")
state = st.session_state

with st.sidebar:
    st.header("Simulation controls")
    name = st.selectbox("Scenario", list(SCENARIOS), key="scenario")
    waves = st.slider("Waves per exit", 1, 3, 2, key="waves")
    risk = st.slider("Caution about smoke", 0.0, 3.0, 1.0, 0.5, key="risk")
    setup = (name, waves, risk)
    start, pause = st.columns(2)
    step, finish = st.columns(2)
    reset = st.button("Reset simulation", key="reset", width="stretch")

if reset or state.get("setup") != setup:
    state.sim = LiveSimulation(
        Scenario(name, SCENARIOS[name].events, waves=waves, risk_aversion=risk)
    )
    state.setup, state.playing, state.message = setup, False, ""
sim = state.sim

if start.button("Start simulation", key="start", type="primary", width="stretch"):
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
    st.error("No group can move. Clear a corridor or remove other people.")

map_tab, agent_tab, perf_tab = st.tabs(["Campus map", "Agents", "Performance"])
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

if state.playing:
    if sim.finished:
        state.playing = False
    else:
        time.sleep(0.6)
        sim.advance(2)
        st.rerun()
