

from pathlib import Path

import folium
import networkx as nx
import osmnx as ox
import streamlit as st
from streamlit_folium import st_folium

from routing import dijkstra


st.set_page_config(page_title="ReRoot London", layout="wide")

DATA_FILE = Path(__file__).resolve().parent / "data" / "new_cross_walk.graphml"


@st.cache_resource
def load_graph():
    """Load the network once and reuse it."""
    return ox.io.load_graphml(DATA_FILE)


graph = load_graph()

# Remember route information between interactions
defaults = {
    "start": None,
    "end": None,
    "last_click": None,
    "route_lines": [],
    "distance": None,
    "route_error": None
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


def clear_route():
    """Reset the selected locations and calculated route."""
    for key, value in defaults.items():
        st.session_state[key] = value


def on_map_click():
    """Process a map click before the interface rerenders."""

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

    # First click, or start a new route after two points
    if st.session_state.start is None or st.session_state.end is not None:
        st.session_state.start = point
        st.session_state.end = None
        st.session_state.route_lines = []
        st.session_state.distance = None
        st.session_state.route_error = None
        return

    # Second click: calculate the route once
    st.session_state.end = point

    try:
        start = st.session_state.start
        end = st.session_state.end

        start_node = ox.distance.nearest_nodes(
            graph, X=start[1], Y=start[0]
        )

        end_node = ox.distance.nearest_nodes(
            graph, X=end[1], Y=end[0]
        )

        route, distance = dijkstra(
            graph, start_node, end_node
        )

        # Prepare the street geometry only once
        route_lines = []

        if len(route) > 1:
            edges = ox.routing.route_to_gdf(graph, route)

            for geometry in edges.geometry:
                segments = (
                    geometry.geoms
                    if geometry.geom_type == "MultiLineString"
                    else [geometry]
                )

                for segment in segments:
                    coords = [
                        [lat, lon]
                        for lon, lat in segment.coords
                    ]
                    route_lines.append(coords)

        st.session_state.route_lines = route_lines
        st.session_state.distance = distance
        st.session_state.route_error = None

    except (nx.NetworkXNoPath, nx.NodeNotFound, ValueError) as error:
        st.session_state.route_error = str(error)


st.title("🌳 ReRoot London")
st.caption("Interactive pedestrian routing — New Cross")

with st.sidebar:
    st.header("Route Planner")

    if st.session_state.start is None:
        st.info("Select a starting point.")
    elif st.session_state.end is None:
        st.info("Now select your destination.")
    else:
        st.success("Route selected.")

    st.button("Clear Route", on_click=clear_route)

    if st.session_state.distance is not None:
        distance = st.session_state.distance
        st.metric("Distance", f"{distance:.0f} m")
        st.metric("Walking time", f"{distance / 5000 * 60:.0f} min")

    if st.session_state.route_error:
        st.error(st.session_state.route_error)


# Keep the base map simple and stable
m = folium.Map(
    location=[51.475, -0.033],
    zoom_start=15,
    control_scale=True
)

# Dynamic layer containing selected points and route
features = folium.FeatureGroup(name="Route")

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

for coords in st.session_state.route_lines:
    folium.PolyLine(
        coords,
        color="#278E71",
        weight=6,
        opacity=0.9
    ).add_to(features)


# Update map features without replacing the whole map
st_folium(
    m,
    key="route_map",
    height=600,
    use_container_width=True,
    returned_objects=["last_clicked"],
    feature_group_to_add=features,
    on_change=on_map_click
)
