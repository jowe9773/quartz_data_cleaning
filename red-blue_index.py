"""
Calculate (Red - Blue) / (Red + Blue) from an RGB GeoTIFF and write the
result out as a single-band GeoTIFF (float32), preserving georeferencing.
"""

from osgeo import gdal
import numpy as np

gdal.UseExceptions()

# ---- variables ----
input_path = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Quartz Creek\RGB Products\20260621\20260621-24_quartz_creek_orthomosaic_aligned_with_20250901.tif"
output_path = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Quartz Creek\RGB Products\20260621\20260621-24_quartz_creek_gb_index_aligned_with_20250901.tif"
red_band_num = 2
blue_band_num = 3
nodata_value = -9999.0
tile_size = 4096  # pixels per tile edge; lower this if still running out of memory
# --------------------

ds = gdal.Open(input_path)
if ds is None:
    raise RuntimeError(f"Could not open {input_path}")

x_size = ds.RasterXSize
y_size = ds.RasterYSize

red_band = ds.GetRasterBand(red_band_num)
blue_band = ds.GetRasterBand(blue_band_num)

driver = gdal.GetDriverByName("GTiff")
out_ds = driver.Create(
    output_path,
    x_size,
    y_size,
    1,
    gdal.GDT_Float32,
    options=["TILED=YES", "COMPRESS=LZW", "BIGTIFF=IF_SAFER"],
)
out_ds.SetGeoTransform(ds.GetGeoTransform())
out_ds.SetProjection(ds.GetProjection())
out_band = out_ds.GetRasterBand(1)
out_band.SetNoDataValue(nodata_value)

n_tiles_x = (x_size + tile_size - 1) // tile_size
n_tiles_y = (y_size + tile_size - 1) // tile_size
total_tiles = n_tiles_x * n_tiles_y
tile_count = 0

for y_off in range(0, y_size, tile_size):
    win_y = min(tile_size, y_size - y_off)
    for x_off in range(0, x_size, tile_size):
        win_x = min(tile_size, x_size - x_off)

        red = red_band.ReadAsArray(x_off, y_off, win_x, win_y).astype(np.float32)
        blue = blue_band.ReadAsArray(x_off, y_off, win_x, win_y).astype(np.float32)

        numerator = red - blue
        denominator = red + blue

        with np.errstate(divide="ignore", invalid="ignore"):
            index = np.where(denominator != 0, numerator / denominator, nodata_value)

        out_band.WriteArray(index.astype(np.float32), x_off, y_off)

        tile_count += 1
        print(f"Processed tile {tile_count}/{total_tiles}", end="\r")

print()  # newline after progress
out_band.FlushCache()

out_ds = None
ds = None

print(f"Wrote index to {output_path}")