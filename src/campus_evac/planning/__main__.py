from src.campus_evac.environment import load_campus
from src.campus_evac.planning import compare_planners, find_route


def _fmt(result) -> str:
    if not result.found:
        return f"NO ROUTE ({result.message})"
    nodes = " -> ".join(result.path)
    return (
        f"{nodes}  |  cost={result.cost:.2f}  "
        f"expanded={result.nodes_expanded}  dest={result.destination}"
    )


def main() -> None:
    campus = load_campus()
    buildings = ["LIB", "CS", "HST", "AUD"]
    exits = campus.exits()
    print(f"Campus: {campus.name}")
    print(f"Exits: {exits}\n")

    for start in buildings:
        print(f"=== From {start} ({campus.G.nodes[start]['label']}) ===")
        chosen = find_route(campus, start, exits)
        print(f"  A* chosen exit: {_fmt(chosen)}")
        table = compare_planners(campus, start, exits)
        print(f"  Dijkstra:       {_fmt(table['dijkstra'])}")
        print(
            f"  same cost={table['same_cost']}  "
            f"A* expanded fewer or equal="
            f"{table['astar_expanded_fewer_or_equal']}"
        )
        print()

    # Show that a blocked corridor is skipped.
    campus.set_blocked("LIB", "J_Q", True)
    print("=== After blocking Library <-> Main Quad ===")
    print(f"  A*: {_fmt(find_route(campus, 'LIB', exits))}")


if __name__ == "__main__":
    main()
