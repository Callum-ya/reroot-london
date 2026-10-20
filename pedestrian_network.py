from pathlib import Path
import osmnx as ox

# Create directory for storing geographical data
data_dir = Path("data")
data_dir.mkdir(exist_ok=True)

# Enable caching to avoid repeated API requests
ox.settings.use_cache = True

# Coordinates of New Cross, London (latitude, longitude)
centre = (51.475, -0.033)

# Download pedestrian network
graph = ox.graph.graph_from_point(
    centre,
    dist=1000,
    network_type="walk"
)

# Display basic graph information
print(f"Nodes: {graph.number_of_nodes()}")
print(f"Edges: {graph.number_of_edges()}")

# Save for future use
ox.io.save_graphml(
    graph,
    filepath=data_dir / "new_cross_walk.graphml"
)

# Generate a visualisation
ox.plot.plot_graph(
    graph,
    save=True,
    show=False,
    filepath=str(data_dir / "new_cross_walk.png")
)

print("Pedestrian network saved successfully!")