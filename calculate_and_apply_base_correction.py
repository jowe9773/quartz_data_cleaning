import pandas as pd
import requests
from pyproj import CRS, Transformer
from datetime import date


# ------------------------------------------------------------------
# FUNCTIONS
# ------------------------------------------------------------------

def dms_to_decimal(degrees, minutes, seconds, sign=1):
    """Convert degrees/minutes/seconds to decimal degrees."""
    return sign * (
        abs(degrees)
        + minutes / 60
        + seconds / 3600
    )


def get_geoid12b_height(latitude, longitude):
    """
    Get GEOID12B geoid height in meters from NOAA.

    NOAA model ID:
        13 = GEOID12B
    """

    url = "https://geodesy.noaa.gov/api/geoid/ght"

    params = {
        "lat": latitude,
        "lon": longitude,
        "model": 13
    }

    response = requests.get(
        url,
        params=params,
        timeout=30
    )

    response.raise_for_status()

    data = response.json()

    return float(data["geoidHeight"])


# ------------------------------------------------------------------
# EDIT THESE
# ------------------------------------------------------------------

# Input and output files
input_csv = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\emlid_data\13082026\post-processed\rs2\DEER_Survey_13082026_rs2_ppk_done_with_float_and_single.csv"
output_csv = r"C:\Users\josie\OneDrive - UCB-O365\Quartz Creek and Restoration\Data\Deer Creek\emlid_data\13082026\post-processed\DEER_Survey_13082026_rs2_final_corrections_with_float_and_single.csv"
# Enter exactly what's on the report; sign is handled separately below.

CSRS_ELL_HEIGHT = 579.78   # meters
CSRS_EPOCH = 2026.6        # observation epoch from CSRS-PPP report


CSRS_LAT_D, CSRS_LAT_M, CSRS_LAT_S = 44, 15, 13.09882
CSRS_LAT_SIGN = 1       # +1 for N, -1 for S

CSRS_LON_D, CSRS_LON_M, CSRS_LON_S = 122, 3, 34.03232
CSRS_LON_SIGN = -1      # +1 for E, -1 for W

CSRS_LAT = dms_to_decimal(
    CSRS_LAT_D,
    CSRS_LAT_M,
    CSRS_LAT_S,
    CSRS_LAT_SIGN
)

CSRS_LON = dms_to_decimal(
    CSRS_LON_D,
    CSRS_LON_M,
    CSRS_LON_S,
    CSRS_LON_SIGN
)

# The base coordinate your Reach actually used in the field,
# already in NAD83 / USFS R6 Albers + NAVD88 height.

FIELD_BASE_EASTING = 435660.7909
FIELD_BASE_NORTHING = 1133990.147
FIELD_BASE_NAVD88 = 608.5290697

# ------------------------------------------------------------------
# CRS DEFINITIONS
# ------------------------------------------------------------------

itrf2020_3d = CRS.from_epsg(9989)       # ITRF2020 Geographic 3D
nad83_2011_3d = CRS.from_epsg(6319)     # NAD83(2011) Geographic 3D
r6_albers = CRS.from_epsg(9674)         # NAD83 / USFS R6 Albers


# ------------------------------------------------------------------
# STEP 1:
# ITRF2020 (epoch 2026.6) -> NAD83(2011)
# ------------------------------------------------------------------

to_nad83 = Transformer.from_crs(
    itrf2020_3d,
    nad83_2011_3d,
    always_xy=True
)

nad83 = to_nad83.transform(
    CSRS_LON,
    CSRS_LAT,
    CSRS_ELL_HEIGHT,
    CSRS_EPOCH
)

lon_2011 = nad83[0]
lat_2011 = nad83[1]
h_2011 = nad83[2]

print("Transform used:")
print(" ", to_nad83.description)
print()

print(
    f"NAD83(2011) geographic:"
    f"\n  Latitude:       {lat_2011:.9f}"
    f"\n  Longitude:      {lon_2011:.9f}"
    f"\n  Ell. height:    {h_2011:.4f} m"
)


# ------------------------------------------------------------------
# STEP 2:
# NAD83(2011) -> GEOID12B -> NAVD88
# ------------------------------------------------------------------

geoid12b = get_geoid12b_height(
    lat_2011,
    lon_2011
)

navd88 = h_2011 - geoid12b

print("\nGEOID12B conversion:")
print(f"  GEOID12B height: {geoid12b:.4f} m")
print(f"  NAVD88 height:   {navd88:.4f} m")


# ------------------------------------------------------------------
# STEP 3:
# NAD83(2011) geographic -> NAD83 / USFS R6 Albers
# ------------------------------------------------------------------

to_albers = Transformer.from_crs(
    nad83_2011_3d,
    r6_albers,
    always_xy=True
)

easting, northing, h_out = to_albers.transform(
    lon_2011,
    lat_2011,
    h_2011
)

print(
    "\nCorrected base position in EPSG:9674 "
    "(NAD83 / USFS R6 Albers):"
)

print(f"  Easting:        {easting:.4f} m")
print(f"  Northing:       {northing:.4f} m")
print(f"  Ell. height:    {h_out:.4f} m")
print(f"  GEOID12B:       {geoid12b:.4f} m")
print(f"  NAVD88:         {navd88:.4f} m")


# ------------------------------------------------------------------
# STEP 4:
# CALCULATE OFFSETS
# ------------------------------------------------------------------

# Horizontal offset
dE = easting - FIELD_BASE_EASTING
dN = northing - FIELD_BASE_NORTHING

# Vertical offset
dZ = navd88 - FIELD_BASE_NAVD88

print(
    "\nOffset to apply to every rover point "
    "(corrected minus field-recorded):"
)

print(f"  dE: {dE:+.4f} m")
print(f"  dN: {dN:+.4f} m")
print(f"  dZ: {dZ:+.4f} m")


# Load CSV
df = pd.read_csv(input_csv)

# Apply shifts
df["Easting"] = df["Easting"] + dE
df["Northing"] = df["Northing"] + dN
df["Elevation"] = df["Elevation"] + dZ

# Save as a new CSV
df.to_csv(output_csv, index=False)

print(f"Saved shifted CSV to: {output_csv}")