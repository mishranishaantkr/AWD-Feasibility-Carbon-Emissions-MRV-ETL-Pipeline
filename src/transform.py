
import pandas as pd
import numpy as np


PERCOLATION_MM_DAY = {"clay": 2.5, "loam": 4.5, "sandy": 7.5}
# Soil Percolation Rates:  how fast ponded water drains : soil profile each day (mm/day) -> Clay retains water well (2.5 mm/day) while sandy soil drains 3x faster (7.5 mm/day)

def transform_and_model_awd( df: pd.DataFrame, soil_type: str = "clay", season_months=(7, 8, 9, 10),  ) -> tuple[pd.DataFrame, pd.DataFrame]:
    
    """Cleans telemetry, flags anomalies, models daily water depth, and aggregates annual MRV (Measurement, Reporting, Verification) metrics.
       Filters the full-year weather dataset down to only the months when rice is actively growing (by default, season_months=(7, 8, 9, 10) for July-October Kharif season
       we can change the 'season_month' as per the location
    
    """

    df = df.sort_values("date").copy()

# 1. Impute short gaps (<=3 days) & flag extreme meteorological anomalies

    numeric_cols = ["PRECTOTCORR", "T2M", "T2M_MAX", "T2M_MIN", "ALLSKY_SFC_SW_DWN", "GWETTOP"]


    # Applies interpolate (method="linear", limit=3) to fill sensor/satellite dropouts(N/A) up to 3 consecutive days.
    df[numeric_cols] = df[numeric_cols].interpolate(method="linear", limit=3)

    # Physical Bounds Audit ( anomaly_flag ): 

    '''Flags rows ( 1 ) when extreme precipitation (>100.0 mm/day) or physical temperature violations ( > 52.0°C or < -5.0°C ) occur.'''

    df["anomaly_flag"] = (
        (df["PRECTOTCORR"] > 100.0) | (df["T2M_MAX"] > 52.0) | (df["T2M_MIN"] < -5.0)
    ).astype(int)


# 2. Estimate Reference & Crop Evapotranspiration (ET0 & Kc=1.15 for paddy rice)

    '''
    ET0 {Reference Evapotranspiration} : it is the baseline amount of water that a standard, well-watered grass field would lose on a given day.
    ETc {Crop Evapotranspiration} : it adjusts that baseline grass number (ET0) for your specific crop—paddy rice—by multiplying it by a Crop Coefficient Kc )
    '''

    temp_range = (df["T2M_MAX"] - df["T2M_MIN"]).clip(lower=0)

    # atmospheric water demand using the Hargreaves-Samani temperature-radiation equation paddy rice crop coefficient ( Kc = 1.15 ) 
    # we can change the crop radiation coefficient as per the crop : Kc

    df["ET0_mm"] = (
        0.0023 * (df["T2M"] + 17.8) * np.sqrt(temp_range) * (df["ALLSKY_SFC_SW_DWN"] * 0.408)
    ).round(2)                                               # converts solar irradiance from MJ/m²/day into equivalent water evaporation depth in mm/day.


    df["ETc_mm"] = (df["ET0_mm"] * 1.15).round(2)


# 3. Filter growing season & simulate daily water table depth (mm)


    # Filters Rice Growing seasons 

    season_df = df[df["date"].dt.month.isin(season_months)].copy()
    season_df["is_dry_day"] = season_df["PRECTOTCORR"] < 2.0        # flags day as 'dry day' if rainfall < 2.0 mm
    percolation = PERCOLATION_MM_DAY.get(soil_type.lower(), 3.0)    #  calculates millimeters of water seep downward through the soil each day : by default for unknown soil name = 3.0 mm/day

    depths, awd_triggers = [], []       # stores daily simulated water depth and status of AWD cycle finished that day or not
    current_depth = 50.0                # Start flooded at +50 mm (+5 cm) : assuming the paddy field starts flooded with 50 mm (5 cm) of standing water above the soil surface(0.0 mm)

    for _, row in season_df.iterrows():

        # Bund {Merh} Overflow Cap (80.0 mm): Standing water above +8 cm (80 mm) spills over the field embankments (bunds) as surface runoff.
        current_depth = min(80.0, current_depth + row["PRECTOTCORR"] - row["ETc_mm"] - percolation)             # To get the Today's water level : it depends on yesterday's water level 

        # min of (current depth + daily rain in mm - sun/plant radiation absorption - water seepage into ground )
 
 
        if current_depth <= -150.0:                 # Reached Safe AWD -15 cm threshold : Irrigation(water) Needed
            awd_triggers.append(1)                  # log 1 if awd_triggers
            depths.append(round(current_depth, 1))  # Log the -150 mm trigger depth
            current_depth = 50.0                    # Re-irrigate{water} to +50 mm for the next day as normal water level
        else:
            awd_triggers.append(0)                   # Irrigation not needed 
            depths.append(round(current_depth, 1))


	# Added two new columns to season_df: water_depth_mm (daily tracked depth) and awd_dry_flag (1 on days irrigation is triggered, 0 otherwise).
    season_df["water_depth_mm"] = depths
    season_df["awd_dry_flag"] = awd_triggers



# 4. Aggregate Annual MRV(Measurement, Reporting, Verification) Feasibility Summary

    summaries = []

    for year, grp in season_df.groupby(season_df["date"].dt.year): # Splits the multi-year dataset into single calendar years (grp) for analysis.

        streaks = grp["is_dry_day"].groupby((~grp["is_dry_day"]).cumsum()).sum() # Counts the length of consecutive dry days.

        # Counts how many times in that year the farm experienced a dry spell lasting 7 or more consecutive days (crucial because soil needs ~7+ rain-free days to dry down to -15 cm for AWD).
        dry_spells_7d = int((streaks >= 7).sum())

        # Counts how many times during the year the water depth hit -150 mm
        awd_cycles = int(grp["awd_dry_flag"].sum())

        # Wet Percentage : Calculates the percentage of days with meaningful rain
        wet_pct = round((grp["PRECTOTCORR"] >= 5.0).mean() * 100, 1)


# Conservative carbon reduction factor based on verified AWD(Alternate Wetting Drying) dry-down cycles

        # Carbon Reduction Percentage 
        reduction_pct = 0.45 if awd_cycles >= 3 else (0.30 if awd_cycles >= 1 else 0.0)

    
        co2e_saved = round(3.64 * reduction_pct, 2) # Reduction percentage to estimate total carbon saved (tCO2e/ha) tonnes/hectare

        # AWD(alternative, wetting and drying) Feasibility flags decision 
        feasibility = (
            "HIGH"
            if (dry_spells_7d >= 3 and wet_pct < 35)
            else ("MODERATE" if dry_spells_7d >= 1 else "LOW")
        )

        summaries.append({
            "farm_id": grp["farm_id"].iloc[0],
            "year": int(year),
            "total_rain_mm": round(grp["PRECTOTCORR"].sum(), 1),
            "wet_days_pct": wet_pct,
            "dry_spells_7d_plus": dry_spells_7d,
            "max_dry_spell_days": int(streaks.max()),
            "simulated_awd_cycles": awd_cycles,
            "est_co2e_reduction_t_ha": co2e_saved,
            "awd_feasibility": feasibility,
        })

    return season_df, pd.DataFrame(summaries)


