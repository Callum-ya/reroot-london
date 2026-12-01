from pathlib import Path
from math import ceil, isfinite

import numpy as np
import osmnx as ox
import rasterio

from rasterio.transform import rowcol
from rasterio.windows import Window, from_bounds
from tqdm import tqdm


# ----------------------------------
# Configuration
# ----------------------------------

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"

NETWORK = DATA / "new_cross_canopy.graphml"

NO2_FILE = (
    DATA / "raw" / "laei2022" / "ASCII"
    / "LAEI2022_V1_NO2.asc"
)

OUTPUT = DATA / "new_cross_environmental.graphml"

SAMPLE_INTERVAL = 10  # metres
WALKING_SPEED = 5000 / 60  # metres per minute
MARGIN = 40  # metres


# ----------------------------------
# 1. Load pedestrian network
# ----------------------------------

print("Loading pedestrian network...", flush=True)

if not NETWORK.exists():
    raise FileNotFoundError(f"Network not found: {NETWORK}")

graph = ox.io.load_graphml(
    NETWORK,
    edge_dtypes={"canopy_fraction": float}
)

print(f"Loaded {graph.number_of_edges():,} pedestrian edges.")


# ----------------------------------
# 2. Load pollution raster
# ----------------------------------

print("\nLoading NO2 pollution data...", flush=True)

if not NO2_FILE.exists():
    raise FileNotFoundError(
        f"NO2 raster not found: {NO2_FILE}"
    )

with rasterio.open(NO2_FILE) as raster:

    print(f"Raster size: {raster.width} x {raster.height}")
    print(f"Resolution: {raster.res}")
    print(f"CRS: {raster.crs}")
    print(f"No-data value: {raster.nodata}")

    # Validate the raster coordinate system
    if raster.crs is None:
        raise ValueError(
            "Pollution raster has no coordinate system."
        )

    if not raster.crs.is_projected:
        raise ValueError(
            "Expected a projected coordinate system."
        )

    # ----------------------------------
    # 3. Project network to raster CRS
    # ----------------------------------

    print("\nProjecting pedestrian network...", flush=True)

    # Use the raster's exact CRS definition.
    # This avoids relying on an EPSG lookup.
    projected = ox.projection.project_graph(
        graph,
        to_crs=raster.crs.to_wkt()
    )

    edges = ox.convert.graph_to_gdfs(
        projected,
        nodes=False,
        edges=True
    )

    print("Network projected successfully.")
    print(f"Network bounds: {edges.total_bounds}")
    print(f"Raster bounds: {raster.bounds}")

    # ----------------------------------
    # 4. Extract local raster window
    # ----------------------------------

    xmin, ymin, xmax, ymax = edges.total_bounds

    study_bounds = (
        xmin - MARGIN,
        ymin - MARGIN,
        xmax + MARGIN,
        ymax + MARGIN
    )

    rb = raster.bounds

    # Check the two geographic areas overlap
    if (
        study_bounds[2] < rb.left
        or study_bounds[0] > rb.right
        or study_bounds[3] < rb.bottom
        or study_bounds[1] > rb.top
    ):
        raise ValueError(
            "Pollution raster does not overlap the network. "
            "Check the coordinate systems."
        )

    # Find the raster cells covering New Cross
    window = from_bounds(
        *study_bounds,
        transform=raster.transform
    )

    # Round pixel positions and clip to raster boundaries
    window = (
        window.round_offsets()
        .round_lengths()
        .intersection(
            Window(
                0, 0,
                raster.width,
                raster.height
            )
        )
    )

    # Read only the local portion of the raster
    pollution_grid = raster.read(
        1,
        window=window,
        masked=True
    )

    grid_transform = raster.window_transform(window)
    nodata = raster.nodata

print(f"Loaded local raster: {pollution_grid.shape}")

if pollution_grid.count() == 0:
    raise ValueError(
        "The selected raster window contains no valid data."
    )


# ----------------------------------
# 5. Sample NO2 along pedestrian edges
# ----------------------------------

print("\nAnalysing pedestrian pollution exposure...")

concentrations = []
missing_edges = []

for (u, v, key), edge in tqdm(
    edges.iterrows(),
    total=len(edges),
    desc="Sampling NO2",
    unit="edge"
):

    geometry = edge.geometry
    geometry_length = geometry.length

    # Calculate how many points to sample
    count = max(
        1,
        ceil(geometry_length / SAMPLE_INTERVAL)
    )

    # Distribute sample points along the street
    points = [
        geometry.interpolate(
            geometry_length * (i + 0.5) / count
        )
        for i in range(count)
    ]

    xs = [point.x for point in points]
    ys = [point.y for point in points]

    # Convert map coordinates to raster row/column indices
    rows, cols = rowcol(
        grid_transform,
        xs,
        ys
    )

    values = []

    for row, col in zip(rows, cols):

        # Skip points outside the raster window
        if not (
            0 <= row < pollution_grid.shape[0]
            and 0 <= col < pollution_grid.shape[1]
        ):
            continue

        value = pollution_grid[row, col]

        # Skip masked cells
        if np.ma.is_masked(value):
            continue

        value = float(value)

        # Skip no-data values
        if nodata is not None and value == nodata:
            continue

        # Ignore invalid or negative concentrations
        if isfinite(value) and value >= 0:
            values.append(value)

    # Do not assume missing data means zero pollution
    if not values:
        missing_edges.append((u, v, key))
        continue

    # Average NO2 concentration across the segment
    mean_no2 = float(np.mean(values))

    # Retrieve actual walking distance
    edge_length = float(graph[u][v][key]["length"])

    # Calculate walking time in minutes
    time_minutes = edge_length / WALKING_SPEED

    # Cumulative concentration-time exposure cost
    pollution_cost = mean_no2 * time_minutes

    # Store results in the original graph
    graph[u][v][key]["no2_concentration"] = mean_no2
    graph[u][v][key]["pollution_cost"] = float(pollution_cost)

    concentrations.append(mean_no2)


# ----------------------------------
# 6. Validate results
# ----------------------------------

print("\nValidating results...", flush=True)

if missing_edges:
    raise ValueError(
        f"{len(missing_edges):,} edges had no valid NO2 samples. "
        "Check raster coverage before using pollution routing."
    )

if not concentrations:
    raise ValueError("No valid pollution values found.")

print("\nPollution analysis complete!")

print(f"Edges analysed: {len(concentrations):,}")
print(f"Mean edge NO2: {np.mean(concentrations):.2f} µg/m³")
print(f"Minimum NO2: {min(concentrations):.2f} µg/m³")
print(f"Maximum NO2: {max(concentrations):.2f} µg/m³")


# ----------------------------------
# 7. Save environmental network
# ----------------------------------

print("\nSaving environmental network...", flush=True)

ox.io.save_graphml(
    graph,
    filepath=OUTPUT
)

print(f"Saved graph: {OUTPUT}")
print("\nReRoot environmental network ready!")
