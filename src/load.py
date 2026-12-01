# Motive : This will provide a perfect timeline to get Paddy cultivation alongwith saving carbon emission. 
# exact time line supported for AWD to get the land dry before cultivation and resultantly produce relatively low Methane CO2e. 


import os
import pandas as pd
import sqlite3


def save_pipeline_outputs(daily_df: pd.DataFrame, summary_df: pd.DataFrame, output_dir: str = "data/processed", mode: str = "both"):  # Options: "csv", "sqlite", or "both"

    """Saves daily water-balance logs and annual MRV( Measurement, Reporting and Verification) summaries to CSV, SQLite, or both."""

    os.makedirs(output_dir, exist_ok=True)

    daily_cols = [
        "farm_id", "date", "PRECTOTCORR", "T2M", "ET0_mm",
        "water_depth_mm", "awd_dry_flag", "anomaly_flag"
    ]
    summary_cols = [
        "farm_id", "year", "total_rain_mm", "wet_days_pct",
        "dry_spells_7d_plus", "max_dry_spell_days",
        "simulated_awd_cycles", "est_co2e_reduction_t_ha", "awd_feasibility"
    ]

    # --- Data Storage endpoint 1 : LOCAL CSV EXPORT (Append/Deduplicate cleanly) ---

    if mode in ("csv", "both"):

        daily_csv = os.path.join(output_dir, "daily_awd_water_balance.csv")
        summary_csv = os.path.join(output_dir, "annual_awd_carbon_summary.csv")
        out_daily = daily_df[daily_cols].copy()
        out_daily["date"] = out_daily["date"].astype(str)

        if os.path.exists(daily_csv):

            existing = pd.read_csv(daily_csv)
            out_daily = pd.concat([existing, out_daily]).drop_duplicates(subset=["farm_id", "date"], keep="last")
        out_daily.to_csv(daily_csv, index=False, encoding="utf-8")
        out_sum = summary_df[summary_cols].copy()

        if os.path.exists(summary_csv):

            existing_s = pd.read_csv(summary_csv)
            out_sum = pd.concat([existing_s, out_sum]).drop_duplicates(subset=["farm_id", "year"], keep="last")

        out_sum.to_csv(summary_csv, index=False, encoding="utf-8")

        print(f"[CSV] Updated -> {daily_csv} & {summary_csv}")



    # --- Data Storage endpoint 2 : RELATIONAL SQLITE MRV WAREHOUSE (Primary-Key Upsert) ---


    if mode in ("sqlite", "both"):
        db_path = os.path.join(output_dir, "mrv_warehouse.db")

        with sqlite3.connect(db_path) as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS daily_awd_logs (
                    farm_id TEXT,
                    date TEXT,
                    PRECTOTCORR REAL,
                    T2M REAL,
                    ET0_mm REAL,
                    water_depth_mm REAL,
                    awd_dry_flag INTEGER,
                    anomaly_flag INTEGER,
                    PRIMARY KEY (farm_id, date)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS annual_mrv_summary (
                    farm_id TEXT,
                    year INTEGER,
                    total_rain_mm REAL,
                    wet_days_pct REAL,
                    dry_spells_7d_plus INTEGER,
                    max_dry_spell_days INTEGER,
                    simulated_awd_cycles INTEGER,
                    est_co2e_reduction_t_ha REAL,
                    awd_feasibility TEXT,
                    PRIMARY KEY (farm_id, year)
                )
            """)

            d_rows = daily_df[daily_cols].astype({"date": str}).values.tolist()

            conn.executemany("INSERT OR REPLACE INTO daily_awd_logs VALUES (?,?,?,?,?,?,?,?)", d_rows)

            s_rows = summary_df[summary_cols].values.tolist()

            conn.executemany("INSERT OR REPLACE INTO annual_mrv_summary VALUES (?,?,?,?,?,?,?,?,?)", s_rows)
            
        print(f"[SQLite] Upserted audit tables -> {db_path}")


    print(os.path.abspath(db_path))