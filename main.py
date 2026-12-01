
from src.extract import fetch_nasa_power_daily
from src.transform import transform_and_model_awd
from src.load import save_pipeline_outputs


FARMS = [
        {"farm_id": "BIHAR_PATNA_01", "lat": 25.5941, "lon": 85.1376, "soil": "clay", "months": (7, 8, 9, 10)},
        {"farm_id": "BIHAR_GAYA_02", "lat": 24.7914, "lon": 85.0002, "soil": "loam", "months": (7, 8, 9, 10)},
        {"farm_id": "BIHAR_PURNEA_01", "lat": 25.777, "lon": 87.482185, "soil": "sandy", "months": (7, 8, 9, 10)}
        ]


if __name__ == "__main__":
    
 for farm in FARMS:
  
    raw_df = fetch_nasa_power_daily(farm["farm_id"], farm["lat"], farm["lon"], "20210101", "20251231")              # We can change the timeline we want data for : default 5 years implimented

    daily_clean, annual_summary = transform_and_model_awd(raw_df, farm["soil"], farm["months"])

    save_pipeline_outputs(daily_clean, annual_summary, mode="both")

    print(annual_summary.to_string(index=False))






