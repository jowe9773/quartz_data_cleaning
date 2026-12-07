
import laspy
import numpy as np
import rasterio
from rasterio.transform import from_origin
 
# ---- settings ----
INPUT_LAS = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\0626_point_clouds_dsms\deer_12032026_tree-free_point_cloud.laz"
OUTPUT_TIF = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\RGB Products\20260623\from_point_cloud/points_ortho_v2.tif"
RESOLUTION = 0.1      # pixel size, in the cloud's horizontal units
CLASSES = None         # None = all points, [2] = ground only
CRS = "EPSG:9674"             # e.g. "EPSG:26913"; None = read from the LAS header
# ------------------
 
las = laspy.read(INPUT_LAS)
 
if "red" not in las.point_format.dimension_names:
    raise SystemExit("This point cloud has no RGB values.")
 
x = np.asarray(las.x)
y = np.asarray(las.y)
z = np.asarray(las.z)
rgb = np.vstack([las.red, las.green, las.blue])
 
if CLASSES is not None:
    keep = np.isin(np.asarray(las.classification), CLASSES)
    x, y, z, rgb = x[keep], y[keep], z[keep], rgb[:, keep]
 
if x.size == 0:
    raise SystemExit("No points left after class filtering.")
 
# LAS colors are usually 16-bit, but some software writes 8-bit values
if rgb.max() > 255:
    rgb = rgb // 257
rgb = rgb.astype(np.uint8)
 
# grid, snapped to multiples of the resolution
xmin = np.floor(x.min() / RESOLUTION) * RESOLUTION
ymax = np.ceil(y.max() / RESOLUTION) * RESOLUTION
col = ((x - xmin) / RESOLUTION).astype(np.int64)
row = ((ymax - y) / RESOLUTION).astype(np.int64)
width = col.max() + 1
height = row.max() + 1
 
# sort from low to high, then take the last (highest) point in each pixel
order = np.argsort(z)
cell = (row * width + col)[order]
_, first_in_reversed = np.unique(cell[::-1], return_index=True)
top = order[::-1][first_in_reversed]
 
# bands 1-3 are RGB, band 4 is alpha (transparent where there are no points)
image = np.zeros((4, height, width), dtype=np.uint8)
image[:3, row[top], col[top]] = rgb[:, top]
image[3, row[top], col[top]] = 255
 
crs = CRS if CRS is not None else las.header.parse_crs()
if crs is not None and not isinstance(crs, str):
    crs = crs.to_wkt()
 
with rasterio.open(
    OUTPUT_TIF, "w", driver="GTiff",
    height=height, width=width, count=4, dtype="uint8",
    crs=crs, transform=from_origin(xmin, ymax, RESOLUTION, RESOLUTION),
    compress="deflate", photometric="RGB", alpha="YES",
) as dst:
    dst.write(image)
 
print(f"Wrote {OUTPUT_TIF}: {width} x {height} pixels, "
      f"{100 * top.size / (width * height):.1f}% filled")
if crs is None:
    print("Warning: no CRS found. Set CRS at the top of the script.")