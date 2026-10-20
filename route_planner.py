
from pathlib import Path
from heapq import heappush, heappop

import osmnx as ox
import networkx as nx
from routing import dijkstra


# Locate our saved network
data_dir = Path(__file__).resolve().parent / "data"
graph = ox.io.load_graphml(data_dir / "new_cross_walk.graphml")

# Example coordinates (latitude, longitude) around New Cross
start = (51.4754, -0.0395)
end = (51.4759, -0.0290)

# Match coordinates to the nearest graph nodes
start_node = ox.distance.nearest_nodes(
    graph, X=start[1], Y=start[0]
)

end_node = ox.distance.nearest_nodes(
    graph, X=end[1], Y=end[0]
)

# Calculate shortest route
route, distance = dijkstra(graph, start_node, end_node)

print(f"Shortest route: {distance:.0f} metres")
print(f"Nodes in route: {len(route)}")

# Verify our result against NetworkX
nx_distance = nx.shortest_path_length(
    graph, start_node, end_node, weight="length"
)

assert abs(distance - nx_distance) < 0.01
print("Dijkstra verification passed!")

# Plot and save the route
ox.plot.plot_graph_route(
    graph,
    route,
    route_color="green",
    route_linewidth=5,
    node_size=0,
    bgcolor="white",
    edge_color="grey",
    save=True,
    show=True,
    filepath=str(data_dir / "shortest_route.png")
)
