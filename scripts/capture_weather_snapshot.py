"""Daily idempotent Open-Meteo weather snapshot collector for longitudinal tracking."""

from __future__ import annotations

import sys
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from config import DATA_DIR
from src.data_loader import DataLoader
from src.india_cities import build_pan_india_districts
from src.weather_api import WeatherAPI

SNAPSHOT_CSV = DATA_DIR / "weather_snapshots.csv"


def main() -> int:
    loader = DataLoader()
    data = loader.load_all()
    core_df = data.get("DIM_DISTRICT", pd.DataFrame())
    if core_df.empty:
        print("No districts found in workbook.")
        return 1
    dist_df = build_pan_india_districts(core_df, include_expansion=True)

    api = WeatherAPI(use_mock=False)
    live_df = api.fetch_all_districts_live(dist_df)
    if live_df.empty:
        print("No weather rows returned.")
        return 1

    today_utc = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    live_df["Snapshot_Date_UTC"] = today_utc
    cols = [
        "Snapshot_Date_UTC", "District_ID", "District_Name", "State", "Region", "Network_Tier",
        "Temperature_C", "Humidity_Pct", "Heat_Index_C", "Wet_Bulb_C",
        "Cooling_Efficacy", "Cooling_Zone", "Wind_kmh", "Rain_mm",
        "Trigger_Tier", "Source",
    ]
    new_rows = live_df[[c for c in cols if c in live_df.columns]].copy()

    if SNAPSHOT_CSV.exists():
        existing = pd.read_csv(SNAPSHOT_CSV)
        combined = pd.concat([existing, new_rows], ignore_index=True)
        combined = combined.drop_duplicates(
            subset=["Snapshot_Date_UTC", "District_ID"], keep="last"
        ).sort_values(["Snapshot_Date_UTC", "District_ID"])
    else:
        combined = new_rows.sort_values(["Snapshot_Date_UTC", "District_ID"])

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    combined.to_csv(SNAPSHOT_CSV, index=False)
    print(f"Saved {len(combined)} total rows ({len(new_rows)} for {today_utc}) from '{api.last_source}' -> {SNAPSHOT_CSV}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
