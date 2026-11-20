import pandas as pd
import numpy as np
import requests
import time
from datetime import date
from pyproj import CRS, Transformer

# ------------------------------------------------------------
# INPUT / OUTPUT
# ------------------------------------------------------------

input_csv = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\emlid_data\13082026\post-processed\rs4\DEER_Survey_13082026_all_corr_with_float_and_single.csv"
output_csv = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\emlid_data\13082026\post-processed\rs4\DEER_Survey_13082026_ppk_done_with_float_and_single.csv"
# Date the GNSS data was actually collected. This drives the
# time-dependent WGS84 -> NAD83(2011) transform below, so update it
# for every survey you process.
survey_date = date(2026, 8, 14)


# ------------------------------------------------------------
# READ CSV
# ------------------------------------------------------------

df = pd.read_csv(input_csv)

df["Correction type"] = np.where(
    df["Easting"].isna(),
    "PPK",
    df["Correction type"]
)


# ------------------------------------------------------------
# SURVEY EPOCH (decimal year)
# ------------------------------------------------------------

def decimal_year(d):
    year_start = date(d.year, 1, 1)
    year_end = date(d.year + 1, 1, 1)
    year_length = (year_end - year_start).days
    days_into_year = (d - year_start).days
    return d.year + days_into_year / year_length


survey_epoch = decimal_year(survey_date)
print(survey_epoch)


# ------------------------------------------------------------
# STEP 1: WGS84 (treated as ITRF2014, at the survey epoch)
#         -> NAD83(2011) at epoch 2010.00
#
# Modern WGS84 (as produced by GNSS receivers, including Emlid) is
# coincident with ITRF2014 at the sub-centimeter level, so it can be
# used directly in place of ITRF2014 with no separate dataset needed.
#
# NAD83(2011), however, is fixed to the North American plate and has
# drifted on the order of 1-2 m from WGS84/ITRF in CONUS. This
# transform corrects lat, lon, AND ellipsoidal height into the frame
# that both the Albers projection and the geoid model below expect.
# Without it, both the Easting/Northing and the NAVD88 elevation are
# computed in mismatched reference frames.
# ------------------------------------------------------------

itrf2014 = CRS.from_epsg(7912)      # ITRF2014, geographic 3D (dynamic)
nad83_2011 = CRS.from_epsg(6319)    # NAD83(2011), geographic 3D

to_nad83 = Transformer.from_crs(itrf2014, nad83_2011, always_xy=True)

# pyproj requires x, y, z, and time to all be the same length when
# passing arrays, so repeat the single survey_epoch value to match.
epoch_array = np.full(len(df), survey_epoch)

lon_nad83, lat_nad83, h_nad83, epoch_nad83 = to_nad83.transform(
    df["Longitude"].values,
    df["Latitude"].values,
    df["Ellipsoidal height"].values,
    epoch_array
)

df["Longitude_NAD83"] = lon_nad83
df["Latitude_NAD83"] = lat_nad83
df["Ellipsoidal height_NAD83"] = h_nad83

# ------------------------------------------------------------
# STEP 2: PROJECT NAD83(2011) LAT/LON TO EASTING/NORTHING
#
# NAD83 / USFS R6 Albers
# EPSG:9674
# ------------------------------------------------------------

to_albers = Transformer.from_crs(
    "EPSG:6318",   # NAD83(2011), geographic 2D
    "EPSG:9674",   # NAD83 / USFS R6 Albers
    always_xy=True
)

df["Easting"], df["Northing"] = to_albers.transform(
    df["Longitude_NAD83"],
    df["Latitude_NAD83"]
)


# ------------------------------------------------------------
# STEP 3: GEOID12B HEIGHT AT NAD83(2011) LAT/LON
# ------------------------------------------------------------

def get_geoid12b_height(latitude, longitude):
    """
    Get GEOID12B geoid height in meters from NOAA.
    Expects NAD83 latitude/longitude.

    NOAA GEOID model ID:
        13 = GEOID12B
        14 = GEOID18
    """

    url = "https://geodesy.noaa.gov/api/geoid/ght"

    params = {
        "lat": latitude,
        "lon": longitude,
        "model": 13
    }

    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()

    data = response.json()

    return float(data["geoidHeight"])


# ------------------------------------------------------------
# STEP 4: NAVD88 = NAD83(2011) ellipsoidal height - GEOID12B height
# ------------------------------------------------------------

geoid_heights = []
navd88_elevations = []

for index, row in df.iterrows():

    latitude = row["Latitude_NAD83"]
    longitude = row["Longitude_NAD83"]
    ellipsoidal_height = row["Ellipsoidal height_NAD83"]

    # Handle missing values
    if (
        pd.isna(latitude)
        or pd.isna(longitude)
        or pd.isna(ellipsoidal_height)
    ):
        geoid_heights.append(float("nan"))
        navd88_elevations.append(float("nan"))
        continue

    try:
        # Get GEOID12B value (NAD83 in, NAD83 out)
        geoid_height = get_geoid12b_height(
            latitude,
            longitude
        )

        # Convert NAD83 ellipsoidal height to NAVD88
        navd88 = ellipsoidal_height - geoid_height

        geoid_heights.append(geoid_height)
        navd88_elevations.append(navd88)

    except Exception as e:

        print(
            f"Could not calculate GEOID12B for row {index} "
            f"(Name={row['Name']}): {e}"
        )

        geoid_heights.append(float("nan"))
        navd88_elevations.append(float("nan"))

    # Small pause between requests
    time.sleep(0.1)


# ------------------------------------------------------------
# ADD RESULTS TO DATAFRAME
# ------------------------------------------------------------

# Keep geoid height for QA/QC
# df["GEOID12B height"] = geoid_heights

# Fill the Elevation column with NAVD88 elevation
df["Elevation"] = navd88_elevations


# ------------------------------------------------------------
# SAVE
# ------------------------------------------------------------

df.to_csv(output_csv, index=False)


# ------------------------------------------------------------
# PRINT RESULTS
# ------------------------------------------------------------

print(f"Saved projected CSV to: {output_csv}")

print(
    df[
        [
            "Name",
            "Longitude",
            "Latitude",
            "Ellipsoidal height",
            "Latitude_NAD83",
            "Longitude_NAD83",
            "Easting",
            "Northing",
            "Elevation"
        ]
    ]
)