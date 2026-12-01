# Project : End-to-End Python Project Guide: AWD Feasibility & Carbon Emissions MRV ETL Pipeline
# Building an Automated Agro-Climatic & Methane Reduction Assessment Pipeline Using NASA POWER Daily API, SQL, Water-Balance Modeling & Statistical EDA

# Extract NASA POWER API daily agroclimatology data

import os 
import time 
import requests 
import numpy as np
import pandas as pd

'''
latitude = input('Enter Latitude')
longitude = input('Enter longitude')
start_date = '20170101'
end_date = '20170201'
'''
#NASA_URL = 'https://power.larc.nasa.gov/api/temporal/daily/point?parameters=T2M&community=SB&longitude={longitude}&latitude={latitude}&start={start_date}&end={end_date}&format=JSON'



# or 

NASA_URL = 'https://power.larc.nasa.gov/api/temporal/daily/point'

PARAMS = 'PRECTOTCORR,T2M,T2M_MAX,T2M_MIN,ALLSKY_SFC_SW_DWN,GWETTOP'


'''
PARAMS = (
    f"PRECTOTCORR,"        # Precipitation Corrected (mm/day) - total daily rain/snow
    f"T2M,"                # Temperature at 2 Meters (°C) - daily average air temp
    f"T2M_MAX,"            # Maximum Temperature at 2 Meters (°C) - daily peak air temp
    f"T2M_MIN,"            # Minimum Temperature at 2 Meters (°C) - daily lowest air temp
    f"ALLSKY_SFC_SW_DWN,"  # All Sky Surface Shortwave Downward Irradiance (MJ/m²/day in AG) - total solar radiation
    f"GWETTOP"             # Surface Soil Wetness (0 to 1) - fraction of soil moisture in top 0-5 cm
)
'''

def fetch_nasa_power_daily(farm_id: str, lat: float, lon: float, start_date: str, end_date: str, raw_dir: str = "../data/raw") -> pd.DataFrame:
        
        """Fetches daily NASA POWER AG variables, replaces -999 flags, and saves a Bronze CSV."""

        os.makedirs(raw_dir, exist_ok=True)

        query = (
                    f"{NASA_URL}?parameters={PARAMS}&community=AG" # AG : agroclimatology / RE : Renewable Energy / SB : Sustainable building
                    f"&longitude={lon}&latitude={lat}&start={start_date}&end={end_date}&format=JSON"    # also supports : CSV, ICASA
                )

        resp = requests.get(query, timeout=30)
        resp.raise_for_status()

        records = resp.json()["properties"]["parameter"]


        df = pd.DataFrame(records)
        df.index = pd.to_datetime(df.index, format="%Y%m%d")
        df.index.name = "date"
        df = df.reset_index()
        df.insert(0, "farm_id", farm_id)

# Standardize NASA's -999 missing value to NaN

        df.replace(-999.0, np.nan, inplace=True)

# Save immutable CSV backup

        raw_path = os.path.join(raw_dir, f"{farm_id}_nasa_raw_{start_date}_{end_date}.csv")
        df.to_csv(raw_path, index=False)
        time.sleep(0.5) # Consider API rate limits during batch runs

        return df


# NOTE : 
"""
    Fetches daily agroclimatology data from NASA POWER API and saves the raw JSON.
    
    Args:
        farm_id: Unique identifier for the farm (used in the output filename).
        lat: Latitude in decimal degrees.
        lon: Longitude in decimal degrees.
        start_date: Start date in 'YYYY-MM-DD' or 'YYYYMMDD' format.
        end_date: End date in 'YYYY-MM-DD' or 'YYYYMMDD' format.
        raw_dir: Directory path where the raw JSON file will be saved.

"""


# NOTE : Test units 
'''

# Test Input :  
start_date = '2025-01-01'
end_date= '2025-01-03'

# NASA POWER strictly requires YYYYMMDD Format

clean_start = start_date.replace("-", "")
clean_end = end_date.replace("-", "")

test_data = fetch_nasa_power_daily(
        farm_id='farm_test_01',
        lat=48.0035,
        lon=85.1376,
        start_date=clean_start,
        end_date=clean_end,
        raw_dir="../data/raw",
)


test_data_2 = fetch_nasa_power_daily(
        farm_id='farm_test_02',
        lat=55.0035,
        lon=78.1376,
        start_date=clean_start,
        end_date=clean_end,
        raw_dir="../data/raw",
)

print("Full DataFrame:")
print(test_data.head())


print("\nT2M (temp at 2m):")
print(test_data[["date", "T2M"]])


'''








