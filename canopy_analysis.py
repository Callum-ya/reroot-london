
from pathlib import Path
from struct import unpack

import geopandas as gpd
import osmnx as ox
import pandas as pd

from shapely import union_all
from tqdm import tqdm


# ----------------------------------
# Configuration
# ----------------------------------

BASE = Path(__file__).resolve().parent
DATA = BASE / "data"

NETWORK = DATA / "new_cross_walk.graphml"
CANOPY_DIR = DATA / "raw" / "canopy_2024"
OUTPUT = DATA / "new_cross_canopy.graphml"

BUFFER_METRES = 6
CRS = "EPSG:27700"


# ----------------------------------
# Helper functions
# ----------------------------------

def tile_bounds(path):
    """Read a shapefile's bounding box without loading its geometry."""
    with path.open("rb") as file:
        file.seek(36)
        return unpack("<4d", file.read(32))


def boxes_intersect(a, b):
    """Return True when two bounding boxes overlap."""
    return not (
        a[2] < b[0] or
        a[0] > b[2] or
        a[3] < b[1] or
        a[1] > b[3]
    )


# ----------------------------------
# 1. Load pedestrian network
# ----------------------------------

print("Loading pedestrian network...", flush=True)

graph = ox.io.load_graphml(NETWORK)

# Project into metres for accurate buffer and area calculations
projected = ox.projection.project_graph(
    graph,
    to_crs=CRS
)

edges = ox.convert.graph_to_gdfs(
    projected,
    nodes=False,
    edges=True
)

print(f"Loaded {len(edges):,} street segments.")

# Extend the study area beyond street edges
xmin, ymin, xmax, ymax = edges.total_bounds

bounds = (
    xmin - BUFFER_METRES - 5,
    ymin - BUFFER_METRES - 5,
    xmax + BUFFER_METRES + 5,
    ymax + BUFFER_METRES + 5
)


# ----------------------------------
# 2. Find relevant canopy tiles
# ----------------------------------

print("\nFinding canopy tiles...", flush=True)

shapefiles = list(CANOPY_DIR.rglob("*.shp"))

if not shapefiles:
    raise FileNotFoundError(
        f"No shapefiles found in {CANOPY_DIR}"
    )

tiles = [
    path
    for path in shapefiles
    if boxes_intersect(tile_bounds(path), bounds)
]

print(f"Found {len(tiles)} relevant canopy tiles.")

if not tiles:
    raise ValueError(
        "No canopy tiles overlap the pedestrian network."
    )


# ----------------------------------
# 3. Load canopy geometry
# ----------------------------------

print("\nLoading canopy geometry...", flush=True)

parts = []

for tile in tqdm(tiles, desc="Reading canopy tiles", unit="tile"):

    # Read only features intersecting the study bounds
    part = gpd.read_file(tile, bbox=bounds)

    if part.empty:
        continue

    if part.crs is None:
        raise ValueError(f"Missing CRS: {tile}")

    if part.crs.to_epsg() != 27700:
        raise ValueError(f"Unexpected CRS in {tile}")

    parts.append(part[["geometry"]])

if not parts:
    raise ValueError("No canopy features found.")

canopy = gpd.GeoDataFrame(
    pd.concat(parts, ignore_index=True),
    geometry="geometry",
    crs=CRS
)

canopy = canopy[
    canopy.geometry.notna() &
    ~canopy.geometry.is_empty
].copy()

print(f"Loaded {len(canopy):,} original canopy geometries.")
print("Geometry types:")
print(canopy.geom_type.value_counts())


# ----------------------------------
# 4. Optimise canopy geometry
# ----------------------------------

print("\nSeparating multipart canopy geometries...", flush=True)

# Split MultiPolygons into individual components
canopy = canopy.explode(ignore_index=True)

print(f"After explode: {len(canopy):,} geometries.")

# Remove geometries outside our study area
canopy = canopy.cx[
    bounds[0]:bounds[2],
    bounds[1]:bounds[3]
].copy()

print(f"Within study area: {len(canopy):,} geometries.")

# Repair invalid geometries only when necessary
invalid = ~canopy.geometry.is_valid

if invalid.any():
    print(f"Repairing {invalid.sum():,} invalid geometries...")
    canopy.loc[invalid, "geometry"] = (
        canopy.loc[invalid, "geometry"].make_valid()
    )

    # Repairs can create multipart geometries
    canopy = canopy.explode(ignore_index=True)

# Keep polygonal geometries
canopy = canopy[
    canopy.geom_type.isin(["Polygon", "MultiPolygon"])
    & ~canopy.geometry.is_empty
].copy()

canopy = canopy.reset_index(drop=True)

if canopy.empty:
    raise ValueError("No usable canopy polygons remain.")

if len(canopy) < 20:
    print(
        "WARNING: Very few separate canopy polygons found. "
        "Check the dataset format and results."
    )

# Build the spatial index once
spatial_index = canopy.sindex

print("Spatial index created successfully.")
print(f"Ready to analyse {len(edges):,} street segments.")


# ----------------------------------
# 5. Calculate street canopy scores
# ----------------------------------

print("\nCalculating canopy coverage...", flush=True)

scores = []

for (u, v, key), edge in tqdm(
    edges.iterrows(),
    total=len(edges),
    desc="Analysing streets",
    unit="edge"
):

    # Create a corridor around this street segment
    corridor = edge.geometry.buffer(BUFFER_METRES)

    fraction = 0.0

    if corridor.area > 0:

        # Find only canopy geometries intersecting this corridor
        matches = spatial_index.query(
            corridor,
            predicate="intersects"
        )

        if len(matches) > 0:

            nearby = canopy.geometry.iloc[matches]

            # Clip the nearby canopy to the corridor first
            clipped = nearby.intersection(corridor)

            # Merge clipped areas to prevent double counting
            combined = union_all(clipped.to_numpy())

            covered_area = combined.area

            fraction = min(
                1.0,
                covered_area / corridor.area
            )

    fraction = float(fraction)

    # Store canopy coverage on the original network
    graph[u][v][key]["canopy_fraction"] = fraction

    scores.append(fraction)


# ----------------------------------
# 6. Save processed network
# ----------------------------------

print("\nSaving environmental network...", flush=True)

ox.io.save_graphml(
    graph,
    filepath=OUTPUT
)

print("\nCanopy analysis completed!")
print(f"Saved graph: {OUTPUT}")

print("\nResults:")
print(f"Street segments: {len(edges):,}")
print(f"Canopy geometries: {len(canopy):,}")
print(f"Average canopy fraction: {sum(scores) / len(scores):.1%}")
print(f"Edges with canopy: {sum(s > 0 for s in scores):,}")
print(f"Edges without canopy: {sum(s == 0 for s in scores):,}")
print(f"Maximum canopy fraction: {max(scores):.1%}")
