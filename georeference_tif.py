
import csv
import os
from osgeo import gdal, osr

# -----------------------------
# User settings
# -----------------------------

INPUT_TIF         = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\Elevation Products\DSM\20260623\20260623-24_deer_creek_dsm_clipped.tif"
POINTS_FILE       = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\Elevation Products\DSM\20260623\202606 to 202509 gcps.points"
OUTPUT_TIF        = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\Elevation Products\DSM\20260623\20260623-24_deer_creek_dsm_clipped_aligned_with_20250901.tif"
# Transformation type
#
# "poly1" = affine
# "poly2" = 2nd-order polynomial (QGIS default)
# "poly3" = 3rd-order polynomial
# "tps"   = Thin Plate Spline
#
TRANSFORM = "poly3"

# Output compression
COMPRESS = "LZW"      # LZW, DEFLATE, ZSTD, NONE
BIGTIFF = "IF_SAFER"

# -----------------------------


def load_gcps(points_file, input_tif):
    """
    Load GCPs from a QGIS Georeferencer .points file.

    QGIS format:
        mapX,mapY,sourceX,sourceY,enable,...

    where:
        mapX/mapY       = target coordinates
        sourceX/sourceY = source raster coordinates (MAP coordinates)

    GDAL expects:
        GCP(target_x,target_y,0, pixel,line)

    Therefore source map coordinates are converted to pixel coordinates
    using the source raster geotransform.
    """

    from osgeo import gdal
    import csv

    # Open source raster
    ds = gdal.Open(input_tif)

    if ds is None:
        raise FileNotFoundError(
            f"Could not open raster: {input_tif}"
        )

    gt = ds.GetGeoTransform()

    if gt is None:
        raise ValueError(
            "Input raster has no geotransform. "
            "Cannot convert source map coordinates to pixels."
        )

    gcps = []

    def map_to_pixel(x, y):
        """
        Convert map coordinates to raster pixel/line.

        Assumes north-up raster:
            gt[2] == 0
            gt[4] == 0
        """

        pixel = (x - gt[0]) / gt[1]
        line = (y - gt[3]) / gt[5]

        return pixel, line


    with open(points_file, newline="") as f:

        reader = csv.reader(f)

        for row in reader:

            # Skip comments and header
            if len(row) == 0:
                continue

            if row[0].startswith("#"):
                continue

            if row[0] == "mapX":
                continue

            # Parse values
            mapX = float(row[0])
            mapY = float(row[1])

            sourceMapX = float(row[2])
            sourceMapY = float(row[3])

            enabled = int(row[4])

            if enabled != 1:
                continue


            # Convert source map coordinates -> pixels
            sourcePixelX, sourcePixelY = map_to_pixel(
                sourceMapX,
                sourceMapY
            )


            # Create GDAL GCP
            gcp = gdal.GCP(
                mapX,
                mapY,
                0,
                sourcePixelX,
                sourcePixelY
            )

            gcps.append(gcp)


    ds = None

    return gcps


def main():

    gcps = load_gcps(
        POINTS_FILE,
        INPUT_TIF
    )

    print(f"Loaded {len(gcps)} GCPs")

    # Correct CRS
    srs = osr.SpatialReference()
    srs.ImportFromEPSG(9674)

    vrt = "temp_gcps.vrt"

    ds = gdal.Translate(
        vrt,
        INPUT_TIF,
        GCPs=gcps,
        outputSRS=srs.ExportToWkt(),
        format="VRT",
    )

    ds = None

    warp_options = {
        "format": "GTiff",
        "dstSRS": srs.ExportToWkt(),
        "creationOptions": [
            f"COMPRESS={COMPRESS}",
            "TILED=YES",
            "PREDICTOR=2",
            f"BIGTIFF={BIGTIFF}",
        ],
        "multithread": True,
    }

    if TRANSFORM == "poly1":
        warp_options["polynomialOrder"] = 1

    elif TRANSFORM == "poly2":
        warp_options["polynomialOrder"] = 2

    elif TRANSFORM == "poly3":
        warp_options["polynomialOrder"] = 3

    elif TRANSFORM == "tps":
        warp_options["tps"] = True

    else:
        raise ValueError("Unknown transformation.")

    print("Warping...")

    gdal.Warp(
        OUTPUT_TIF,
        vrt,
        **warp_options
    )

    os.remove(vrt)

    print("Done.")
    print(OUTPUT_TIF)


if __name__ == "__main__":
    main()