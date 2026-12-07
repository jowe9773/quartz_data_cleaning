import os
from osgeo import gdal

# -----------------------
# User settings
# -----------------------

input_tif = r"c:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\RGB Products\20260623\20260623-24_deer_creek_orthomosaic_aligend_with_20250901.tif"
output_dir = r"c:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\RGB Products\20260623\tiles"

tile_size = 4096          # pixels
jpeg_quality = 90
target_epsg = "EPSG:3857"

# -----------------------

os.makedirs(output_dir, exist_ok=True)

# Reproject if necessary
vrt = os.path.join(output_dir, "temp_3857.vrt")

print("Reprojecting (if needed)...")

gdal.Warp(
    vrt,
    input_tif,
    dstSRS=target_epsg,
    format="VRT",
    multithread=True,
)

ds = gdal.Open(vrt)

width = ds.RasterXSize
height = ds.RasterYSize

print(f"Raster size: {width} x {height}")

count = 1

for y in range(0, height, tile_size):

    rows = min(tile_size, height - y)

    for x in range(0, width, tile_size):

        cols = min(tile_size, width - x)

        outfile = os.path.join(
            output_dir,
            f"tile_{count:04d}.tif"
        )

        print(f"Writing {outfile}")

        gdal.Translate(
            outfile,
            ds,
            srcWin=[x, y, cols, rows],
            creationOptions=[
                "COMPRESS=JPEG",
                f"JPEG_QUALITY={jpeg_quality}",
                "TILED=YES",
                "BIGTIFF=IF_SAFER"
            ]
        )

        count += 1

print("Done!")