from pathlib import Path
from math import radians, sin, cos, asin, sqrt, isfinite
from routing import dijkstra

import osmnx as ox

DATA_FILE = (
    Path(__file__).resolve().parent
    / "data" / "new_cross_environmental.graphml"
)

GREEN_PENALTY = 10.0
WALKING_SPEED = 5000 / 60
MAX_SNAP_DISTANCE = 150

ROUTE_WEIGHTS = {
    "Shortest": "length",
    "Green-aware": "green_cost",
    "Cleanest Air": "pollution_cost"
}

def load_network():
    if not DATA_FILE.exists():
        raise FileNotFoundError(
            "Environmental graph missing. "
            "Run pollution_analysis.py first."
        )

    graph = ox.io.load_graphml(
        DATA_FILE,
        edge_dtypes={
            "canopy_fraction": float,
            "no2_concentration": float,
            "pollution_cost": float
        }
    )

    for _, _, _, edge in graph.edges(keys=True, data=True):
        length = float(edge["length"])
        canopy = float(edge["canopy_fraction"])
        no2 = float(edge["no2_concentration"])
        pollution = float(edge["pollution_cost"])

        if not (
            length >= 0
            and 0 <= canopy <= 1
            and no2 >= 0
            and pollution >= 0
            and all(isfinite(x) for x in (
                length, canopy, no2, pollution
            ))
        ):
            raise ValueError("Invalid environmental edge values.")

        edge["green_cost"] = length * (
            1 + GREEN_PENALTY * (1 - canopy)
        )

    return graph

def distance_metres(point_a, point_b):
    """Calculate geographical distance between two coordinates."""

    lat1, lon1 = map(radians, point_a)
    lat2, lon2 = map(radians, point_b)

    dlat = lat2 - lat1
    dlon = lon2 - lon1

    a = (
        sin(dlat / 2) ** 2
        + cos(lat1) * cos(lat2)
        * sin(dlon / 2) ** 2
    )

    return 2 * 6371000 * asin(min(1, sqrt(a)))

def nearest_network_node(graph, point):
    """Find a walkable node close to the selected location."""

    node = ox.distance.nearest_nodes(
        graph,
        X=point[1],
        Y=point[0]
    )

    node_point = (
        graph.nodes[node]["y"],
        graph.nodes[node]["x"]
    )

    if distance_metres(point, node_point) > MAX_SNAP_DISTANCE:
        raise ValueError(
            "Selected point is too far from the "
            "downloaded walking network."
        )

    return node

def route_details(graph, route, weight):
    """Calculate distance, canopy and NO2 exposure."""

    edges = ox.routing.route_to_gdf(
        graph,
        route,
        weight=weight
    )

    lengths = edges["length"].astype(float)
    canopy = edges["canopy_fraction"].astype(float)
    no2 = edges["no2_concentration"].astype(float)

    distance = float(lengths.sum())
    if distance <= 0:
        raise ValueError("The selected journey has no walking distance.")
    
    walking_time = distance / WALKING_SPEED

    mean_canopy = float(
        (lengths * canopy).sum() / distance
    )

    mean_no2 = float(
        (lengths * no2).sum() / distance
    )

    exposure = float(
        (lengths * no2).sum() / WALKING_SPEED
    )

    lines = []

    for geometry in edges.geometry:

        segments = (
            geometry.geoms
            if geometry.geom_type == "MultiLineString"
            else [geometry]
        )

        for segment in segments:
            lines.append([
                [lat, lon]
                for lon, lat in segment.coords
            ])

    return {
        "nodes": route,
        "distance": distance,
        "time": walking_time,
        "canopy": mean_canopy,
        "no2": mean_no2,
        "exposure": exposure,
        "lines": lines
    }

def calculate_routes(graph, start, end):
    """Calculate all three routes for a selected journey."""

    start_node = nearest_network_node(graph, start)
    end_node = nearest_network_node(graph, end)

    if start_node == end_node:
        raise ValueError("Choose two different locations.")

    results = {}

    for name, weight in ROUTE_WEIGHTS.items():

        route, _ = dijkstra(
            graph,
            start_node,
            end_node,
            weight=weight
        )

        results[name] = route_details(
            graph,
            route,
            weight
        )

    return results