# AWD Feasibility & Carbon MRV ETL Pipeline

**Can a rice field realistically practise Alternate Wetting and Drying (AWD) here, and is it worth pursuing?**

This project answers that question from open satellite data. It pulls daily climate data from the **NASA POWER API**, simulates how a paddy field would dry down through the growing season, and classifies every farm and year into one of three feasibility statuses:

| Status | Meaning |
|---|---|
| 🟢 **HIGH** | The weather regularly gives enough dry-down windows for AWD |
| 🟡 **MODERATE** | Some dry-down windows exist, but they are limited or inconsistent |
| 🔴 **LOW** | Rainfall leaves little or no room for a proper dry-down |

Results are written to CSV (easy to open in Excel) and to a SQLite database (easy to query and audit).

> **Scope note:** this is a *rainfall-based feasibility* screen, not an "AWD potential" estimate. It looks at what the weather allows. It does not account for irrigation infrastructure, soil drainage, water rights, or farmer adoption. The carbon numbers are indicative screening values, not credit-grade quantification.

---

## Table of contents

1. [Background](#background)
2. [What the pipeline produces](#what-the-pipeline-produces)
3. [How it works](#how-it-works)
4. [How feasibility is decided](#how-feasibility-is-decided)
5. [Project structure](#project-structure)
6. [Getting started](#getting-started)
7. [Configuring farms and seasons](#configuring-farms-and-seasons)
8. [Storage: CSV and SQLite](#storage-csv-and-sqlite)
9. [Querying the results](#querying-the-results)
10. [Model assumptions](#model-assumptions)
11. [Limitations](#limitations)
12. [Roadmap](#roadmap)
13. [Data source and licensing](#data-source-and-licensing)

---

## Background

Rice grown in continuously flooded paddies is a significant source of methane (CH₄), a potent greenhouse gas. **Alternate Wetting and Drying (AWD)** reduces those emissions by letting the field drain periodically, typically until the water level sits about 15 cm below the soil surface, before re-flooding. Reductions are commonly reported in the range of 30% to 48%, which is why AWD is a popular basis for agricultural carbon-credit projects.

AWD has a physical prerequisite: **the field must actually be able to dry down**. In regions with heavy or frequent rain, the water keeps getting topped up and the field never drains far enough. Before investing in field programmes, sensors, or a carbon project, it helps to screen locations on a simple question:

> Does the climate give farmers enough dry windows during the season, in most years?

This pipeline automates that screening. The end product is a **ranked shortlist of locations** by seasonal feasibility, built from reproducible, open data.

## What the pipeline produces

For every farm and year, the pipeline writes one summary row. Example output (`annual_awd_carbon_summary.csv`):

```csv
farm_id,year,total_rain_mm,wet_days_pct,dry_spells_7d_plus,max_dry_spell_days,simulated_awd_cycles,est_co2e_reduction_t_ha,awd_feasibility
Farm_01,2021,796.7,38.2,2,12,0,0.0,MODERATE
```

### Column guide

| Column | Meaning |
|---|---|
| `farm_id` | Identifier of the farm or location |
| `year` | Season year |
| `total_rain_mm` | Total rainfall during the growing-season months |
| `wet_days_pct` | Share of season days with 5 mm or more of rain |
| `dry_spells_7d_plus` | Number of runs of 7 or more consecutive dry days (under 2 mm rain each) |
| `max_dry_spell_days` | Length of the longest dry run in the season |
| `simulated_awd_cycles` | Times the simulated field drained to the −150 mm AWD trigger |
| `est_co2e_reduction_t_ha` | Indicative CO₂e saved per hectare, from the cycle count |
| `awd_feasibility` | Final status: `HIGH`, `MODERATE`, or `LOW` |

### Reading the example row

`Farm_01` in 2021 received about 797 mm of rain, with 38.2% of days counted as wet. It had **2 dry spells of 7+ days**, the longest lasting 12 days, so it is rated **MODERATE**: dry windows exist, but there are fewer than the 3 required for HIGH, and wet days exceed the 35% limit.

Note that `simulated_awd_cycles` is 0 in this row. That is not a contradiction. The feasibility rating is based on the **rainfall pattern** (dry spells and wet-day share), while the cycle count comes from the **simulated water balance**, which only logs a cycle when the field drains all the way down to −150 mm. A 12-day dry spell can be too short for that, depending on evapotranspiration and soil percolation. So a location can show real dry windows (MODERATE) while still not reaching the full drain-down in the simulation, and the carbon estimate stays at 0.0.

A second table, `daily_awd_water_balance.csv`, holds the day-by-day detail behind each summary: rainfall, temperature, ET₀, simulated water depth, AWD trigger flag, and anomaly flag.

## How it works

```
                 ┌───────────────┐
 NASA POWER ───► │    EXTRACT    │ ──► data/raw/  (Bronze: untouched daily CSVs)
 daily API       └──────┬────────┘
                        ▼
                 ┌───────────────┐
                 │   TRANSFORM   │  clean, flag anomalies, estimate ET₀/ETc,
                 │               │  simulate daily water depth, count dry spells
                 └──────┬────────┘
                        ▼
                 ┌───────────────┐      ┌─► daily_awd_water_balance.csv
                 │     LOAD      │ ─────┼─► annual_awd_carbon_summary.csv
                 │  csv / sqlite │      └─► mrv_warehouse.db  (SQLite)
                 │    / both     │
                 └───────────────┘
```

| Stage | File | Responsibility |
|---|---|---|
| **Extract** | `src/extract.py` | Calls the NASA POWER daily point API (`community=AG`, no API key), converts NASA's `-999` missing-value flag to `NaN`, and saves an unmodified raw CSV per farm and date range |
| **Transform** | `src/transform.py` | Fills short gaps (up to 3 days), flags anomalies, estimates evapotranspiration, simulates daily field water depth, counts dry spells and AWD cycles, assigns the feasibility status |
| **Load** | `src/load.py` | Writes outputs to CSV, SQLite, or both, deduplicating on keys so re-runs never create duplicate rows |
| **Orchestrate** | `main.py` | Loops over every farm: extract, transform, load, then prints the summary |

### NASA POWER variables used

| Variable | Unit | Role |
|---|---|---|
| `PRECTOTCORR` | mm/day | Bias-corrected rainfall: field recharge and dry-day streaks |
| `T2M`, `T2M_MAX`, `T2M_MIN` | °C | Evapotranspiration estimate and anomaly checks |
| `ALLSKY_SFC_SW_DWN` | MJ/m²/day | Solar energy driving crop water loss |
| `GWETTOP` | 0–1 | Surface soil wetness, for cross-checking dry-down windows |

## How feasibility is decided

Each season is summarised from daily data, then rated with three transparent rules.

**Definitions**
- **Dry day:** rainfall below 2 mm
- **Wet day:** rainfall of 5 mm or more
- **Dry spell:** a run of 7 or more consecutive dry days

**Classification**

| Status | Rule |
|---|---|
| **HIGH** | at least 3 dry spells **and** fewer than 35% wet days |
| **MODERATE** | at least 1 dry spell |
| **LOW** | no dry spell of 7+ days |

The thresholds are simple on purpose, so anyone can read, challenge, and tune them. They are not a published standard.

### Water-balance simulation

The pipeline tracks daily water depth relative to the soil surface:

```
Depth(t) = Depth(t-1) + Rain(t) − ETc(t) − Percolation(soil type)
```

- The season starts flooded at **+50 mm** and is capped at **+80 mm**
- When depth reaches **−150 mm**, the field is re-flooded to +50 mm and one **AWD cycle** is logged
- **ETc = ET₀ × 1.15** (crop coefficient for paddy rice)
- Percolation: clay 2.5, loam 4.5, sandy 7.5 mm/day

### Indicative carbon estimate

Baseline continuously flooded rice is assumed at about 1.30 kg CH₄/ha/day, which is about **3.64 tCO₂e/ha** over a 100-day season (GWP100 = 28). Reductions are then applied from the simulated cycle count:

| Simulated AWD cycles | Assumed CH₄ reduction | `est_co2e_reduction_t_ha` |
|---|---|---|
| 0 | 0% | 0.00 |
| 1–2 | 30% | 1.09 |
| 3 or more | 45% | 1.64 |

## Project structure

```
AWD-Feasibility-Carbon-Emissions-MRV-ETL-Pipeline/
├── config/                       # Farm / location metadata
├── data/
│   ├── raw/                      # Bronze: raw NASA POWER CSVs, one per farm and date range
│   └── processed/
│       ├── daily_awd_water_balance.csv     # Daily water depth and flags
│       ├── annual_awd_carbon_summary.csv   # Seasonal feasibility summary
│       └── mrv_warehouse.db                # SQLite warehouse
├── src/
│   ├── extract.py
│   ├── transform.py
│   └── load.py
├── main.py                       # Pipeline orchestrator
└── AWD_Feasibility_Carbon_MRV_Pipeline_Explainer.pdf
```

## Getting started

**Requirements:** Python 3.10 or newer and an internet connection (no API key needed).

```bash
# 1. Clone the repository
git clone https://github.com/<your-username>/AWD-Feasibility-Carbon-Emissions-MRV-ETL-Pipeline.git
cd AWD-Feasibility-Carbon-Emissions-MRV-ETL-Pipeline

# 2. Create and activate a virtual environment
python -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 3. Install dependencies
pip install pandas numpy requests

# 4. Run the pipeline
python main.py
```

After the run you will find:
- raw NASA downloads in `data/raw/`
- the daily log and seasonal summary in `data/processed/` as CSV
- the same tables in `data/processed/mrv_warehouse.db`
- a printed summary table in your terminal, with one row per farm and year

## Configuring farms and seasons

Each location needs an ID, coordinates, a soil type (`clay`, `loam`, or `sandy`), and the months that count as the growing season.

```python
FARMS = [
    {"farm_id": "BIHAR_PATNA_01", "lat": 25.5941, "lon": 85.1376, "soil": "clay", "months": (7, 8, 9, 10)},
    {"farm_id": "BIHAR_GAYA_02",  "lat": 24.7914, "lon": 85.0002, "soil": "loam", "months": (7, 8, 9, 10)},
]
```

The default months (July to October) cover the Kharif monsoon season. The date range for the NASA download is set in `main.py` (for example `"20210101"` to `"20251231"`). To screen new regions, such as provinces across Southeast Asia, add their coordinates and seasons to the list and re-run.

## Storage: CSV and SQLite

`save_pipeline_outputs(daily_df, summary_df, mode=...)` supports three modes:

| Mode | Writes | Best for |
|---|---|---|
| `"csv"` | CSV files only | Quick inspection in Excel or Google Sheets |
| `"sqlite"` | SQLite database only | SQL queries, joins, repeatable runs |
| `"both"` (default) | Both | Sharing results and keeping a queryable record |

**Safe re-runs:** CSV rows are deduplicated on `(farm_id, date)` and `(farm_id, year)`, and SQLite uses `INSERT OR REPLACE` on the same composite primary keys. Running the pipeline twice will not create duplicate rows.

## Querying the results

Rank locations by how often they offer dry-down windows:

```sql
SELECT farm_id,
       ROUND(AVG(dry_spells_7d_plus), 1)   AS avg_dry_spells,
       ROUND(AVG(max_dry_spell_days), 1)   AS avg_longest_dry_spell,
       SUM(awd_feasibility = 'HIGH')       AS high_years,
       SUM(awd_feasibility = 'MODERATE')   AS moderate_years,
       SUM(awd_feasibility = 'LOW')        AS low_years
FROM annual_mrv_summary
GROUP BY farm_id
ORDER BY high_years DESC, avg_dry_spells DESC;
```

Find how consistent a location is across years:

```sql
SELECT farm_id, year, total_rain_mm, awd_feasibility
FROM annual_mrv_summary
WHERE farm_id = 'BIHAR_PATNA_01'
ORDER BY year;
```

## Model assumptions

- **Dry and wet day thresholds** (2 mm and 5 mm) and the **7-day dry-spell length** are screening conventions that you can adjust in `transform.py`.
- **Missing data:** gaps of up to 3 days are filled by linear interpolation. Longer gaps stay missing.
- **Anomaly flag:** days with rainfall above 100 mm or maximum temperature above 50 °C are flagged for review.
- **Evapotranspiration:** a simplified temperature-and-radiation approximation, scaled by a paddy crop coefficient of 1.15.
- **Soil:** one fixed percolation rate per soil class.

## Limitations

- **Coarse grid:** NASA POWER data covers roughly 0.5° × 0.625° cells. It smooths over local rainfall differences and field conditions.
- **Weather only:** a HIGH rating means the *climate* allows AWD, not that a specific farm can implement it.
- **Simplified hydrology:** no groundwater table, bund height, surface runoff, or irrigation supply.
- **Simplified ET₀:** not a full FAO-56 Penman-Monteith calculation.
- **Indicative carbon numbers:** credit-grade MRV, for example under Verra VM0042 or Gold Standard, requires field-level data and an approved methodology.

## Roadmap

- [ ] Cross-check rainfall against a second source, such as Open-Meteo historical weather
- [ ] Screen candidate provinces across Southeast Asia and export a ranked shortlist
- [ ] Heatmap of feasible dry-down windows by province and season
- [ ] EDA charts: water-depth hydrograph with the −150 mm trigger line
- [ ] Dry-season (Rabi) support alongside Kharif
- [ ] `requirements.txt`, unit tests, and retry/backoff handling in the extractor

## Data source and licensing

Climate data comes from the [NASA POWER Daily API](https://power.larc.nasa.gov/docs/services/api/temporal/daily/). Please review NASA POWER's data-use and citation terms, especially before any commercial use.

## Author

`Nishant Kumar Mishra` · [LinkedIn](https://www.linkedin.com/in/mishranishaant/)

## License

MIT