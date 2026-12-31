from __future__ import annotations

import plotly.graph_objects as go

NODE_STYLE = {
    "building": ("#33658A", "square", "Building"),
    "junction": ("#AAB7B8", "circle", "Junction"),
    "exit": ("#0B6E4F", "diamond", "Emergency exit"),
    "assembly": ("#7A5C99", "triangle-up", "Assembly point"),
}
AGENT_COLORS = [
    "#E4572E",
    "#1B9AAA",
    "#C49A00",
    "#8E44AD",
    "#D6336C",
    "#2F9E44",
    "#495057",
    "#8D5524",
    "#0050B3",
]


def campus_map(sim, shown: list[str]) -> go.Figure:
    campus, pos = sim.campus, sim.campus.positions()
    rows = sim.agent_rows()
    fig = go.Figure()
    styles = {
        "Open path": ("#C5CED1", "solid", 3),
        "Smoke": ("#F29E4C", "solid", 7),
        "Blocked": ("#D62828", "dash", 6),
    }
    lines = {name: ([], []) for name in styles}
    mids = ([], [], [])
    for u, v, data in campus.G.edges(data=True):
        kind = (
            "Blocked"
            if data["blocked"]
            else "Smoke" if frozenset((u, v)) in sim.smoky else "Open path"
        )
        lines[kind][0].extend([pos[u][0], pos[v][0], None])
        lines[kind][1].extend([pos[u][1], pos[v][1], None])
        mids[0].append((pos[u][0] + pos[v][0]) / 2)
        mids[1].append((pos[u][1] + pos[v][1]) / 2)
        mids[2].append(
            f"{u} - {v}<br>{data['distance']:.0f} m<br>"
            f"{data['congestion']}/{data['capacity']} people<br>{kind}"
        )
    for name, (color, dash, width) in styles.items():
        fig.add_scatter(
            x=lines[name][0],
            y=lines[name][1],
            mode="lines",
            name=name,
            line={"color": color, "dash": dash, "width": width},
            hoverinfo="skip",
        )
    fig.add_scatter(
        x=mids[0],
        y=mids[1],
        mode="markers",
        hovertext=mids[2],
        hoverinfo="text",
        marker={"size": 12, "opacity": 0},
        showlegend=False,
    )

    colors = {r["id"]: AGENT_COLORS[i % len(AGENT_COLORS)] for i, r in enumerate(rows)}
    for row in rows:
        if row["id"] in shown and len(row["route"]) > 1:
            fig.add_scatter(
                x=[pos[n][0] for n in row["route"]],
                y=[pos[n][1] for n in row["route"]],
                mode="lines",
                name=f"{row['id']} route",
                opacity=0.75,
                line={"color": colors[row["id"]], "width": 4},
            )
    for kind, (color, symbol, name) in NODE_STYLE.items():
        ids = campus.nodes_of_type(kind)
        fig.add_scatter(
            x=[pos[n][0] for n in ids],
            y=[pos[n][1] for n in ids],
            name=name,
            mode="markers+text",
            text=ids,
            textposition="bottom center",
            hovertext=[campus.G.nodes[n]["label"] for n in ids],
            hoverinfo="text",
            marker={
                "color": color,
                "symbol": symbol,
                "size": 17,
                "line": {"color": "white", "width": 1},
            },
        )
    stacked: dict[tuple, int] = {}
    for row in rows:
        x, y = pos[row["from"]]
        if row["to"]:  # part-way along a corridor
            x, y = (x + pos[row["to"]][0]) / 2, (y + pos[row["to"]][1]) / 2
        n = stacked[(x, y)] = stacked.get((x, y), 0) + 1
        fig.add_scatter(
            x=[x],
            y=[y + 3.2 * n],
            mode="markers+text",
            text=[row["id"]],
            textfont={"color": "white", "size": 10},
            showlegend=False,
            hovertext=f"{row['id']}: {row['students']} students, {row['status']}",
            hoverinfo="text",
            marker={"size": 23, "color": colors[row["id"]]},
        )
    fig.update_layout(
        height=640,
        margin={"l": 0, "r": 0, "t": 10, "b": 0},
        plot_bgcolor="#F7F9F9",
        legend={"orientation": "h", "y": -0.02},
    )
    fig.update_xaxes(visible=False)
    fig.update_yaxes(visible=False, scaleanchor="x")
    return fig


def line_chart(history, column: int, title: str) -> go.Figure:
    fig = go.Figure(
        go.Scatter(
            x=[h[0] for h in history],
            y=[h[column] for h in history],
            mode="lines",
            line={"color": "#0B6E4F", "shape": "hv"},
        )
    )
    fig.update_layout(
        title=title,
        height=300,
        xaxis_title="Seconds",
        margin={"l": 10, "r": 10, "t": 45, "b": 10},
    )
    return fig


def bar_chart(labels, values, title: str) -> go.Figure:
    fig = go.Figure(go.Bar(x=labels, y=values, marker_color="#33658A"))
    fig.update_layout(
        title=title, height=300, margin={"l": 10, "r": 10, "t": 45, "b": 10}
    )
    return fig
