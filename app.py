
from pathlib import Path

import folium
import networkx as nx
import osmnx as ox
import streamlit as st
from streamlit_folium import st_folium

from routing import dijkstra


st.set_page_config(page_title="ReRoot London", layout="wide")

DATA_FILE = (
    Path(__file__).resolve().parent
    / "data" / "new_cross_canopy.graphml"
)

GREEN_PENALTY = 10.0

# Our first successful example
EXAMPLE_START = (51.4812563, -0.0300462)
EXAMPLE_END = (51.4667585, -0.040992)


@st.cache_resource
def load_network():
    graph = ox.io.load_graphml(
        DATA_FILE,
        edge_dtypes={"canopy_fraction": float}
    )

    # Calculate environmental routing costs
    for _, _, _, edge in graph.edges(keys=True, data=True):
        length = float(edge["length"])
        canopy = float(edge["canopy_fraction"])

        edge["green_cost"] = length * (
            1 + GREEN_PENALTY * (1 - canopy)
        )

    return graph


graph = load_network()

defaults = {
    "start": None,
    "end": None,
    "last_click": None,
    "short_lines": [],
    "green_lines": [],
    "short_stats": None,
    "green_stats": None,
    "route_error": None
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


def route_details(route, weight):
    """Return route geometry, distance and canopy coverage."""

    edges = ox.routing.route_to_gdf(
        graph, route, weight=weight
    )

    lengths = edges["length"].astype(float)
    canopy = edges["canopy_fraction"].astype(float)

    distance = float(lengths.sum())

    coverage = (
        float((lengths * canopy).sum() / distance)
        if distance > 0 else 0.0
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
        "distance": distance,
        "canopy": coverage,
        "lines": lines
    }


def calculate_routes():
    """Calculate and compare both routes."""

    start = st.session_state.start
    end = st.session_state.end

    if start is None or end is None:
        return

    st.session_state.route_error = None

    try:
        start_node = ox.distance.nearest_nodes(
            graph, X=start[1], Y=start[0]
        )

        end_node = ox.distance.nearest_nodes(
            graph, X=end[1], Y=end[0]
        )

        if start_node == end_node:
            raise ValueError("Choose two different locations.")

        shortest, _ = dijkstra(
            graph, start_node, end_node, weight="length"
        )

        greener, _ = dijkstra(
            graph, start_node, end_node, weight="green_cost"
        )

        short = route_details(shortest, "length")
        green = route_details(greener, "green_cost")

        st.session_state.short_lines = short["lines"]
        st.session_state.green_lines = green["lines"]

        st.session_state.short_stats = short
        st.session_state.green_stats = green

    except (nx.NetworkXNoPath, nx.NodeNotFound, ValueError) as error:
        st.session_state.route_error = str(error)


def reset_route():
    for key in defaults:
        st.session_state[key] = (
            [] if key in ("short_lines", "green_lines")
            else None
        )


def load_example():
    st.session_state.start = EXAMPLE_START
    st.session_state.end = EXAMPLE_END
    st.session_state.last_click = None
    calculate_routes()


def on_map_click():
    data = st.session_state.get("route_map") or {}
    clicked = data.get("last_clicked")

    if not clicked:
        return

    point = (
        round(clicked["lat"], 7),
        round(clicked["lng"], 7)
    )

    if point == st.session_state.last_click:
        return

    st.session_state.last_click = point

    if st.session_state.start is None or st.session_state.end is not None:
        st.session_state.start = point
        st.session_state.end = None
        st.session_state.short_lines = []
        st.session_state.green_lines = []
        st.session_state.short_stats = None
        st.session_state.green_stats = None
        st.session_state.route_error = None

    else:
        st.session_state.end = point
        calculate_routes()


# ----------------------------------
# Interface
# ----------------------------------

st.title("🌳 ReRoot London")
st.caption("Find greener walking routes through New Cross")

with st.sidebar:
    st.header("Route Planner")

    st.button(
        "Try greener route example",
        on_click=load_example
    )

    st.button(
        "Clear route",
        on_click=reset_route
    )

    if st.session_state.start is None:
        st.info("Click to select your starting point.")
    elif st.session_state.end is None:
        st.info("Click to select your destination.")
    else:
        st.success("Both routes calculated!")

    short = st.session_state.short_stats
    green = st.session_state.green_stats

    if short and green:
        st.subheader("Shortest route")
        st.metric("Distance", f"{short['distance']:.0f} m")
        st.metric("Canopy", f"{short['canopy']:.1%}")

        st.subheader("Green-aware route")
        st.metric("Distance", f"{green['distance']:.0f} m")
        st.metric("Canopy", f"{green['canopy']:.1%}")

        detour = (
            (green["distance"] / short["distance"] - 1) * 100
        )

        improvement = (
            green["canopy"] - short["canopy"]
        ) * 100

        st.divider()
        st.metric("Additional walking", f"{detour:.1f}%")
        st.metric(
            "Canopy improvement",
            f"{improvement:+.1f} percentage points"
        )

    if st.session_state.route_error:
        st.error(st.session_state.route_error)


# ----------------------------------
# Interactive map
# ----------------------------------

m = folium.Map(
    location=[51.475, -0.033],
    zoom_start=14,
    control_scale=True
)

features = folium.FeatureGroup(name="Routes")

# Orange = shortest distance
for line in st.session_state.short_lines:
    folium.PolyLine(
        line,
        color="#E58A38",
        weight=7,
        opacity=0.9,
        tooltip="Shortest route"
    ).add_to(features)

# Green dashed = greener alternative
for line in st.session_state.green_lines:
    folium.PolyLine(
        line,
        color="#16845B",
        weight=5,
        opacity=0.95,
        dash_array="10, 8",
        tooltip="Green-aware route"
    ).add_to(features)

if st.session_state.start:
    folium.CircleMarker(
        st.session_state.start,
        radius=7,
        color="green",
        fill=True,
        fill_opacity=1,
        tooltip="Start"
    ).add_to(features)

if st.session_state.end:
    folium.CircleMarker(
        st.session_state.end,
        radius=7,
        color="red",
        fill=True,
        fill_opacity=1,
        tooltip="Destination"
    ).add_to(features)

st_folium(
    m,
    key="route_map",
    height=600,
    use_container_width=True,
    returned_objects=["last_clicked"],
    feature_group_to_add=features,
    on_change=on_map_click
)

st.caption(
    "Canopy coverage is estimated from mapped tree canopy "
    "within a 6-metre corridor around each street segment. "
    "It is not a direct measurement of shade or temperature."
)

