from __future__ import annotations

from pathlib import Path

import matplotlib

# Tests and CLI save a PNG; they should not need a popup window.
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import networkx as nx
from matplotlib.lines import Line2D

from src.campus_evac.environment.campus_graph import (
    PROJECT_ROOT,
    CampusGraph,
    load_campus,
)

# Colors by node type.
NODE_COLORS = {
    "building": "#3B6D9A",
    "junction": "#B0B7C3",
    "exit": "#C44B4B",
    "assembly": "#3D8B5A",
}

DEFAULT_IMAGE = PROJECT_ROOT / "results" / "campus_map.png"


def draw_campus(
    campus: CampusGraph | None = None,
    *,
    save_path: str | Path | None = DEFAULT_IMAGE,
    show: bool = False,
    title: str | None = None,
):
    """Plot buildings, junctions, exits, assembly points, and paths.

    Blocked edges are drawn as dashed red lines.
    """
    campus = campus if campus is not None else load_campus()
    graph = campus.G
    pos = campus.positions()

    fig, ax = plt.subplots(figsize=(11, 9))
    ax.set_facecolor("#F7F5F0")
    fig.patch.set_facecolor("white")

    # Draw open paths first, then blocked paths on top so they stand out.
    open_edges = [(u, v) for u, v, d in graph.edges(data=True) if not d.get("blocked")]
    blocked_edges = [(u, v) for u, v, d in graph.edges(data=True) if d.get("blocked")]

    nx.draw_networkx_edges(
        graph,
        pos,
        ax=ax,
        edgelist=open_edges,
        width=2.0,
        edge_color="#8A8378",
        alpha=0.85,
    )
    if blocked_edges:
        nx.draw_networkx_edges(
            graph,
            pos,
            ax=ax,
            edgelist=blocked_edges,
            width=2.4,
            edge_color="#C44B4B",
            style="dashed",
        )

    # One NetworkX call per type so the legend matches the colors.
    for node_type, color in NODE_COLORS.items():
        nodelist = campus.nodes_of_type(node_type)
        if not nodelist:
            continue
        size = 900 if node_type == "junction" else 1200
        nx.draw_networkx_nodes(
            graph,
            pos,
            ax=ax,
            nodelist=nodelist,
            node_color=color,
            node_size=size,
            edgecolors="white",
            linewidths=1.2,
        )

    labels = {node: graph.nodes[node].get("label", node) for node in graph.nodes}
    nx.draw_networkx_labels(
        graph,
        pos,
        labels=labels,
        ax=ax,
        font_size=7.5,
        font_color="#1F1F1F",
    )

    edge_labels = {
        (u, v): f"{int(d['distance'])}m" for u, v, d in graph.edges(data=True)
    }
    nx.draw_networkx_edge_labels(
        graph,
        pos,
        edge_labels=edge_labels,
        ax=ax,
        font_size=6,
        font_color="#5C564C",
        rotate=False,
    )

    legend_handles = [
        Line2D(
            [0],
            [0],
            marker="o",
            color="none",
            markerfacecolor=color,
            markeredgecolor="white",
            markersize=10,
            label=label,
        )
        for label, color in (
            ("Building", NODE_COLORS["building"]),
            ("Junction", NODE_COLORS["junction"]),
            ("Emergency exit", NODE_COLORS["exit"]),
            ("Assembly point", NODE_COLORS["assembly"]),
        )
    ]
    legend_handles.append(
        Line2D([0], [0], color="#8A8378", lw=2, label="Walkable path")
    )
    legend_handles.append(
        Line2D(
            [0],
            [0],
            color="#C44B4B",
            lw=2,
            linestyle="--",
            label="Blocked path",
        )
    )
    ax.legend(
        handles=legend_handles,
        loc="upper right",
        frameon=True,
        framealpha=0.95,
        fontsize=8,
    )

    ax.set_title(title or campus.name, fontsize=13, pad=12)
    ax.set_aspect("equal")
    ax.axis("off")

    # Caption box with counts — handy for the project report.
    stats = campus.summary()
    caption = (
        f"{stats['nodes']} nodes  ·  {stats['edges']} paths  ·  "
        f"{stats['exits']} exits  ·  {stats['blocked_edges']} blocked"
    )
    ax.text(
        0.02,
        0.02,
        caption,
        transform=ax.transAxes,
        fontsize=8,
        color="#5C564C",
    )

    fig.tight_layout()

    if save_path is not None:
        out = Path(save_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        fig.savefig(out, dpi=140, bbox_inches="tight")

    if show:
        plt.show()
    else:
        plt.close(fig)

    return fig, ax


def main() -> None:
    campus = load_campus()
    print(campus.summary())
    draw_campus(campus, save_path=DEFAULT_IMAGE, show=False)
    print(f"Saved map to {DEFAULT_IMAGE}")


if __name__ == "__main__":
    main()
