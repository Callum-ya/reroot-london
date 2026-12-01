from pathlib import Path
from math import radians, sin, cos, asin, sqrt, isfinite

import folium
import networkx as nx
import osmnx as ox
import streamlit as st
from streamlit_folium import st_folium

from routing import dijkstra


# ----------------------------------
# Configuration
# ----------------------------------

st.set_page_config(
    page_title="ReRoot London",
    page_icon="🌳",
    layout="wide"
)

DATA_FILE = (
    Path(__file__).resolve().parent
    / "data" / "new_cross_environmental.graphml"
)

GREEN_PENALTY = 10.0
WALKING_SPEED = 5000 / 60  # metres per minute
MAX_SNAP_DISTANCE = 150  # metres

EXAMPLE_START = (51.4812563, -0.0300462)
EXAMPLE_END = (51.4667585, -0.040992)

ROUTE_WEIGHTS = {
    "Shortest": "length",
    "Green-aware": "green_cost",
    "Cleanest Air": "pollution_cost"
}

ROUTE_COLORS = {
    "Shortest": "#E58A38",
    "Green-aware": "#16845B",
    "Cleanest Air": "#2878C8"
}


# ----------------------------------
# 1. Load environmental network
# ----------------------------------

@st.cache_resource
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

    # Validate attributes and calculate green costs
    for _, _, _, edge in graph.edges(
        keys=True, data=True
    ):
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
            raise ValueError(
                "Invalid environmental edge values."
            )

        edge["green_cost"] = length * (
            1 + GREEN_PENALTY * (1 - canopy)
        )

    return graph


try:
    graph = load_network()
except (FileNotFoundError, ValueError, KeyError) as error:
    st.error(str(error))
    st.stop()


# ----------------------------------
# 2. Session state
# ----------------------------------

defaults = {
    "start": None,
    "end": None,
    "last_click": None,
    "results": {},
    "route_error": None
}

for key, value in defaults.items():
    if key not in st.session_state:
        st.session_state[key] = value


# ----------------------------------
# 3. Route calculations
# ----------------------------------

def distance_metres(point_a, point_b):
    """Approximate geographic distance between coordinates."""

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


def nearest_network_node(point):
    """Find a walkable node close to the selected point."""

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


def route_details(route, weight):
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
    walking_time = distance / WALKING_SPEED

    # Length-weighted mean environmental scores
    mean_canopy = float(
        (lengths * canopy).sum() / distance
    )

    mean_no2 = float(
        (lengths * no2).sum() / distance
    )

    # Cumulative NO2 concentration-time exposure
    exposure = float(
        (lengths * no2).sum() / WALKING_SPEED
    )

    # Extract road geometry for map display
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


def calculate_routes():
    """Calculate all three routes for the selected journey."""

    start = st.session_state.start
    end = st.session_state.end

    if start is None or end is None:
        return

    st.session_state.results = {}
    st.session_state.route_error = None

    try:
        start_node = nearest_network_node(start)
        end_node = nearest_network_node(end)

        if start_node == end_node:
            raise ValueError(
                "Choose two different locations."
            )

        results = {}

        for name, weight in ROUTE_WEIGHTS.items():

            route, _ = dijkstra(
                graph,
                start_node,
                end_node,
                weight=weight
            )

            results[name] = route_details(
                route,
                weight
            )

        st.session_state.results = results

    except (
        nx.NetworkXNoPath,
        nx.NodeNotFound,
        ValueError,
        KeyError
    ) as error:
        st.session_state.route_error = str(error)


# ----------------------------------
# 4. Interface callbacks
# ----------------------------------

def clear_route():
    """Remove selected locations and results."""

    st.session_state.start = None
    st.session_state.end = None
    st.session_state.last_click = None
    st.session_state.results = {}
    st.session_state.route_error = None


def load_example():
    """Load a journey where green routing previously differed."""

    st.session_state.start = EXAMPLE_START
    st.session_state.end = EXAMPLE_END
    st.session_state.last_click = None

    calculate_routes()


def on_map_click():
    """Handle user-selected map locations."""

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

    if (
        st.session_state.start is None
        or st.session_state.end is not None
    ):
        # First click, or begin a new journey
        st.session_state.start = point
        st.session_state.end = None
        st.session_state.results = {}
        st.session_state.route_error = None

    else:
        # Second click: calculate all routes
        st.session_state.end = point
        calculate_routes()


# ----------------------------------
# 5. Sidebar
# ----------------------------------

st.title("🌳 ReRoot London")
st.caption("Find greener, cleaner walking routes through New Cross")

with st.sidebar:

    st.header("Route Planner")

    st.button(
        "Try example journey",
        on_click=load_example,
        width="stretch"
    )

    st.button(
        "Clear route",
        on_click=clear_route,
        width="stretch"
    )

    if st.session_state.start is None:
        st.info("Click the map to choose your start.")

    elif st.session_state.end is None:
        st.info("Click again to choose your destination.")

    else:
        st.success("Journey selected.")

    st.divider()

    st.subheader("Display routes")

    visible_routes = st.multiselect(
        "Select routes to display",
        options=list(ROUTE_WEIGHTS),
        default=list(ROUTE_WEIGHTS)
    )

    if st.session_state.route_error:
        st.error(st.session_state.route_error)


# ----------------------------------
# 6. Route comparison
# ----------------------------------

results = st.session_state.results

# ----------------------------------
# 7. Interactive map
# ----------------------------------

m = folium.Map(
    location=[51.475, -0.033],
    zoom_start=14,
    control_scale=True,
    inertia=False
)

features = folium.FeatureGroup(name="Routes")

# Draw shortest first, then environmental alternatives
for name in ROUTE_WEIGHTS:

    if name not in visible_routes:
        continue

    if name not in results:
        continue

    details = results[name]

    for line in details["lines"]:

        folium.PolyLine(
            line,
            color=ROUTE_COLORS[name],
            weight=6 if name == "Shortest" else 5,
            opacity=0.9,
            dash_array=None if name == "Shortest" else "10, 7",
            tooltip=name
        ).add_to(features)


# Starting point
if st.session_state.start is not None:

    folium.CircleMarker(
        st.session_state.start,
        radius=8,
        color="green",
        fill=True,
        fill_opacity=1,
        tooltip="Start"
    ).add_to(features)


# Destination
if st.session_state.end is not None:

    folium.CircleMarker(
        st.session_state.end,
        radius=8,
        color="red",
        fill=True,
        fill_opacity=1,
        tooltip="Destination"
    ).add_to(features)


st_folium(
    m,
    key="route_map",
    height=620,
    use_container_width=True,
    returned_objects=["last_clicked"],
    feature_group_to_add=features,
    on_change=on_map_click
)

st.caption(
    "NO₂ values are based on LAEI 2022 modelled "
    "annual-average concentrations, not live measurements. "
    "Canopy coverage is estimated within a six-metre street "
    "corridor and does not directly measure pedestrian shade."
)

# ----------------------------------
# 8. Route comparison
# ----------------------------------

if results:

    st.subheader("Route Comparison")

    summary = []

    for name, details in results.items():
        summary.append({
            "Route": name,
            "Distance": f"{details['distance']:.0f} m",
            "Walking time": f"{details['time']:.1f} min",
            "Canopy": f"{details['canopy']:.1%}",
            "Mean NO₂": f"{details['no2']:.1f} µg/m³",
            "NO₂ exposure": f"{details['exposure']:.1f}"
        })

    st.dataframe(
        summary,
        hide_index=True,
        use_container_width=True
    )

    shortest = results["Shortest"]
    cleanest = results["Cleanest Air"]

    if shortest["exposure"] > 0:

        reduction = (
            1 - cleanest["exposure"] / shortest["exposure"]
        ) * 100

        detour = (
            cleanest["distance"] / shortest["distance"] - 1
        ) * 100

        col1, col2 = st.columns(2)

        with col1:
            st.metric(
                "Modelled NO₂ exposure reduction",
                f"{reduction:.1f}%"
            )

        with col2:
            st.metric(
                "Cleanest Air distance detour",
                f"{detour:.1f}%"
            )

    if (
        results["Shortest"]["nodes"]
        == results["Cleanest Air"]["nodes"]
    ):
        st.info(
            "For this journey, the shortest route "
            "also minimises modelled NO₂ exposure."
        )

