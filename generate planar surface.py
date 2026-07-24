"""
Create a synthetic sloped surface from a line shapefile and save as GeoTIFF.

The line is assigned a slope (rise/run). Elevation at any raster cell is
determined by:
  1. Finding where the cell projects onto the line (linear referencing)
  2. Computing the along-line distance ("station") to that projected point
  3. Elevation = start_elevation + slope * station

This gives a surface that is flat in cross-section (perpendicular to the
line) but follows the line's along-line slope, extending a fixed width to
either side. Because true linear referencing is used (not nearest-vertex
lookup), the surface stays smooth through bends instead of faceting.

Requires: geopandas, shapely>=2.0, rasterio, numpy
"""

import numpy as np
import geopandas as gpd
import shapely
from shapely.geometry import MultiLineString
from shapely.ops import linemerge
import rasterio
from rasterio.transform import from_origin
from rasterio.features import rasterize

# ------------------ USER SETTINGS ------------------
line_shapefile = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\Area of Interest Vectors\Deer_Creek_Valley_Centerline.shp"
output_tif = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\Area of Interest Vectors\Deer_Creek_Valley.tif"

slope = -0.0211             # rise/run; negative = elevation decreases in the direction of line digitization
start_elevation = 622   # elevation at station = 0 (the start of the line)

width_each_side = 500     # buffer distance to either side of the line, in CRS units (e.g. meters)
cell_size = 0.5           # output raster resolution, in CRS units

cap_style = 2              # buffer end cap: 1=round, 2=flat, 3=square (flat is usually what you want)
nodata_value = -9999.0
# -----------------------------------------------------


def main():
    gdf = gpd.read_file(line_shapefile)
    crs = gdf.crs

    # Merge to a single continuous LineString (handles multiple features / MultiLineString)
    geoms = list(gdf.geometry)
    merged = linemerge(geoms) if len(geoms) > 1 else geoms[0]
    if isinstance(merged, MultiLineString):
        parts = list(merged.geoms)
        merged = max(parts, key=lambda g: g.length)
        print("Warning: input line has disconnected parts; using the longest continuous part.")
    line = merged

    # Buffer defines the corridor extent (width_each_side on both sides)
    corridor = line.buffer(width_each_side, cap_style=cap_style)

    minx, miny, maxx, maxy = corridor.bounds
    width_px = int(np.ceil((maxx - minx) / cell_size))
    height_px = int(np.ceil((maxy - miny) / cell_size))

    transform = from_origin(minx, maxy, cell_size, cell_size)

    # Mask of cells inside the corridor
    mask = rasterize(
        [(corridor, 1)],
        out_shape=(height_px, width_px),
        transform=transform,
        fill=0,
        dtype="uint8",
    ).astype(bool)

    rows, cols = np.where(mask)
    xs, ys = rasterio.transform.xy(transform, rows, cols, offset="center")
    xs = np.array(xs)
    ys = np.array(ys)

    # Vectorized linear referencing (shapely >= 2.0): along-line distance to each point's projection
    points = shapely.points(xs, ys)
    stations = shapely.line_locate_point(line, points)

    elevations = start_elevation + slope * stations

    surface = np.full((height_px, width_px), nodata_value, dtype="float32")
    surface[rows, cols] = elevations.astype("float32")

    with rasterio.open(
        output_tif,
        "w",
        driver="GTiff",
        height=height_px,
        width=width_px,
        count=1,
        dtype="float32",
        crs=crs,
        transform=transform,
        nodata=nodata_value,
    ) as dst:
        dst.write(surface, 1)

    print(f"Wrote {output_tif} ({width_px} x {height_px} px, cell size {cell_size})")


if __name__ == "__main__":
    main()