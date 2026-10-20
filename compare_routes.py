
from pathlib import Path

import osmnx as ox

from routing import dijkstra


DATA = Path(__file__).resolve().parent / "data"
NETWORK = DATA / "new_cross_canopy.graphml"

GREEN_PENALTY = 0.75

# Load network with numerical canopy scores
graph = ox.io.load_graphml(
    NETWORK,
    edge_dtypes={"canopy_fraction": float}
)

# Calculate green-aware cost for every edge
for u, v, key, edge in graph.edges(keys=True, data=True):
    length = float(edge["length"])
    canopy = float(edge["canopy_fraction"])

    edge["green_cost"] = length * (
        1 + GREEN_PENALTY * (1 - canopy)
    )


def route_stats(route, weight):
    """Calculate actual distance and length-weighted canopy coverage."""

    # Select the correct parallel edges for this routing mode
    edges = ox.routing.route_to_gdf(
        graph, route, weight=weight
    )

    lengths = edges["length"].astype(float)
    canopies = edges["canopy_fraction"].astype(float)

    distance = lengths.sum()

    coverage = (
        (lengths * canopies).sum() / distance
        if distance > 0 else 0
    )

    return distance, coverage


# Use the same locations as our existing example
start = (51.4754, -0.0395)
end = (51.4759, -0.0290)

start_node = ox.distance.nearest_nodes(
    graph, X=start[1], Y=start[0]
)

end_node = ox.distance.nearest_nodes(
    graph, X=end[1], Y=end[0]
)

# Calculate both routes
shortest_route, _ = dijkstra(
    graph, start_node, end_node, weight="length"
)

green_route, _ = dijkstra(
    graph, start_node, end_node, weight="green_cost"
)

# Compare actual route characteristics
short_dist, short_canopy = route_stats(
    shortest_route, "length"
)

green_dist, green_canopy = route_stats(
    green_route, "green_cost"
)

print("\nSHORTEST ROUTE")
print(f"Distance: {short_dist:.0f} m")
print(f"Canopy coverage: {short_canopy:.1%}")

print("\nGREEN-AWARE ROUTE")
print(f"Distance: {green_dist:.0f} m")
print(f"Canopy coverage: {green_canopy:.1%}")

print("\nCOMPARISON")
print(f"Additional walking: {green_dist - short_dist:.0f} m")
print(f"Canopy difference: {(green_canopy - short_canopy) * 100:+.1f} percentage points")
print(f"Routes identical: {shortest_route == green_route}")


print("\nGREEN ROUTING EXPERIMENT")

# Test different strengths of environmental preference
for penalty in [0.75, 1.5, 3.0, 5.0, 10.0]:

    # Recalculate edge costs for this penalty
    for u, v, key, edge in graph.edges(keys=True, data=True):
        length = float(edge["length"])
        canopy = float(edge["canopy_fraction"])

        edge["green_cost"] = length * (
            1 + penalty * (1 - canopy)
        )

    # Calculate the route with updated environmental costs
    route, _ = dijkstra(
        graph,
        start_node,
        end_node,
        weight="green_cost"
    )

    # Calculate actual distance and canopy coverage
    distance, coverage = route_stats(route, "green_cost")

    print(f"\nPenalty: {penalty}")
    print(f"Distance: {distance:.0f} m")
    print(f"Canopy: {coverage:.1%}")
    print(f"Different route: {route != shortest_route}")


import random
import networkx as nx

print("\nSEARCHING FOR GREEN ROUTE ALTERNATIVES")

# The previous experiment leaves green_cost at penalty 10.
# Explicitly set it again so the test is reproducible.
penalty = 10.0

for u, v, key, edge in graph.edges(keys=True, data=True):
    length = float(edge["length"])
    canopy = float(edge["canopy_fraction"])
    edge["green_cost"] = length * (1 + penalty * (1 - canopy))

# Fixed seed gives us reproducible test journeys
rng = random.Random(42)
nodes = list(graph.nodes)

found = 0

for i in range(100):
    start, end = rng.sample(nodes, 2)

    try:
        shortest, _ = dijkstra(
            graph, start, end, weight="length"
        )

        greenest, _ = dijkstra(
            graph, start, end, weight="green_cost"
        )

    except nx.NetworkXNoPath:
        continue

    short_dist, short_canopy = route_stats(
        shortest, "length"
    )

    # Ignore very short journeys
    if short_dist < 500:
        continue

    green_dist, green_canopy = route_stats(
        greenest, "green_cost"
    )

    # Find routes with a meaningful improvement in canopy
    if green_canopy > short_canopy + 0.01:

        found += 1

        print(f"\nAlternative {found}")
        print(f"Shortest: {short_dist:.0f}m, {short_canopy:.1%} canopy")
        print(f"Greener:  {green_dist:.0f}m, {green_canopy:.1%} canopy")

        detour = (green_dist / short_dist - 1) * 100
        print(f"Additional distance: {detour:.1f}%")

        print(
            "Start:",
            graph.nodes[start]["y"],
            graph.nodes[start]["x"]
        )

        print(
            "End:",
            graph.nodes[end]["y"],
            graph.nodes[end]["x"]
        )

        # Stop after finding three examples
        if found == 3:
            break

print(f"\nFound {found} greener alternatives.")

