"""Multi-provider live weather engine (OpenWeather optional -> Open-Meteo free -> Climatology fallback)."""

from __future__ import annotations

import logging
import os
from datetime import datetime, timedelta
from typing import Any

import numpy as np
import pandas as pd
import requests

from config import OPEN_METEO_BASE_URL, OPENWEATHER_BASE_URL
from utils.helpers import classify_heat_trigger

logger = logging.getLogger(__name__)

# WMO weather codes returned by Open-Meteo
WMO_LABELS: dict[int, tuple[str, str]] = {
    0: ("Clear", "clear sky"),
    1: ("Clear", "mainly clear"),
    2: ("Clouds", "partly cloudy"),
    3: ("Clouds", "overcast"),
    45: ("Haze", "fog"),
    48: ("Haze", "depositing rime fog"),
    51: ("Drizzle", "light drizzle"),
    53: ("Drizzle", "moderate drizzle"),
    55: ("Drizzle", "dense drizzle"),
    61: ("Rain", "slight rain"),
    63: ("Rain", "moderate rain"),
    65: ("Rain", "heavy rain"),
    80: ("Rain", "rain showers"),
    81: ("Rain", "moderate showers"),
    82: ("Rain", "violent showers"),
    95: ("Thunderstorm", "thunderstorm"),
    96: ("Thunderstorm", "thunderstorm with hail"),
    99: ("Thunderstorm", "severe thunderstorm"),
}


def _read_secret(name: str, default: str = "") -> str:
    """Safely read from environment or Streamlit secrets without failing outside Streamlit."""
    env_val = os.getenv(name)
    if env_val is not None and env_val.strip():
        return env_val.strip()
    try:
        import streamlit as st

        if name in st.secrets:
            return str(st.secrets[name]).strip()
    except Exception:
        pass
    return default


def compute_noaa_heat_index(temp_c: float, rh_pct: float) -> float:
    """Compute NOAA Rothfusz heat index in Celsius."""
    t_f = temp_c * 9.0 / 5.0 + 32.0
    r = float(np.clip(rh_pct, 5.0, 100.0))
    if t_f < 80.0:
        hi_f = 0.5 * (t_f + 61.0 + (t_f - 68.0) * 1.2 + r * 0.094)
        return round((hi_f - 32.0) * 5.0 / 9.0, 1)

    hi_f = (
        -42.379
        + 2.04901523 * t_f
        + 10.14333127 * r
        - 0.22475541 * t_f * r
        - 0.00683783 * t_f * t_f
        - 0.05481717 * r * r
        + 0.00122874 * t_f * t_f * r
        + 0.00085282 * t_f * r * r
        - 0.00000199 * t_f * t_f * r * r
    )
    if r < 13.0 and 80.0 <= t_f <= 112.0:
        hi_f -= ((13.0 - r) / 4.0) * np.sqrt((17.0 - abs(t_f - 95.0)) / 17.0)
    elif r > 85.0 and 80.0 <= t_f <= 87.0:
        hi_f += ((r - 85.0) / 10.0) * ((87.0 - t_f) / 5.0)
    return round((hi_f - 32.0) * 5.0 / 9.0, 1)


def compute_wet_bulb_temp(temp_c: float, rh_pct: float) -> float:
    """Estimate wet-bulb temperature (°C) using Stull (2011) empirical approximation."""
    rh = float(np.clip(rh_pct, 5.0, 99.0))
    tw = (
        temp_c * np.arctan(0.151977 * np.sqrt(rh + 8.313659))
        + np.arctan(temp_c + rh)
        - np.arctan(rh - 1.676331)
        + 0.00391838 * (rh ** 1.5) * np.arctan(0.023101 * rh)
        - 4.686035
    )
    return round(float(tw), 1)


def evaporative_cooling_efficacy(temp_c: float, rh_pct: float) -> tuple[float, str]:
    """Return 0-100 suitability score and label based on wet-bulb depression."""
    tw = compute_wet_bulb_temp(temp_c, rh_pct)
    depression = max(0.0, temp_c - tw)
    # Typical evaporative cooler achieves ~75-85% of wet-bulb depression
    score = float(np.clip((depression / 14.0) * 100.0, 5.0, 100.0))
    if score >= 65 and rh_pct <= 45:
        return round(score, 1), "Optimal (Hot-Dry)"
    if score >= 42:
        return round(score, 1), "Moderate"
    return round(score, 1), "Humid-Constrained"


class WeatherAPI:
    """Live weather client with zero hardcoded secrets and batched all-district fetching."""

    def __init__(self, api_key: str | None = None, use_mock: bool | None = None):
        self.api_key = api_key if api_key is not None else _read_secret("WEATHER_API_KEY", "")
        if use_mock is None:
            self.use_mock = _read_secret("USE_MOCK_WEATHER", "false").lower() == "true"
        else:
            self.use_mock = use_mock
        self.last_source: str = "Climatology Baseline"

    @staticmethod
    def get_heat_index(temperature: float, humidity: float) -> float:
        return compute_noaa_heat_index(temperature, humidity)

    def fetch_all_districts_live(self, district_df: pd.DataFrame) -> pd.DataFrame:
        """Fetch current weather across all districts in one batched call with clean fallback."""
        if district_df is None or district_df.empty:
            return pd.DataFrame()
        required = {"District_ID", "District_Name", "Latitude", "Longitude"}
        if not required.issubset(district_df.columns):
            return pd.DataFrame()

        if self.use_mock:
            self.last_source = "Climatology Simulation (Offline Mode)"
            return self._mock_all_districts(district_df)

        # 1) Try chunked batched Open-Meteo (free, zero key required, safe for 60+ cities)
        try:
            chunk_size = 25
            rows = []
            ts_str = datetime.now().strftime("%Y-%m-%d %H:%M")
            d_records = list(district_df.iterrows())
            for start in range(0, len(d_records), chunk_size):
                chunk = d_records[start:start + chunk_size]
                lats = ",".join(f"{float(r['Latitude']):.4f}" for _, r in chunk)
                lons = ",".join(f"{float(r['Longitude']):.4f}" for _, r in chunk)
                params = {
                    "latitude": lats,
                    "longitude": lons,
                    "current": "temperature_2m,relative_humidity_2m,apparent_temperature,precipitation,weather_code,cloud_cover,wind_speed_10m,surface_pressure",
                    "timezone": "Asia/Kolkata",
                }
                resp = requests.get(OPEN_METEO_BASE_URL, params=params, timeout=10)
                resp.raise_for_status()
                payload = resp.json()
                items = payload if isinstance(payload, list) else [payload]

                for idx, (_, drow) in enumerate(chunk):
                    item = items[idx] if idx < len(items) else items[0]
                    cur = item.get("current", {})
                    temp = float(cur.get("temperature_2m", 32.0))
                    rh = float(cur.get("relative_humidity_2m", 45.0))
                    hi = compute_noaa_heat_index(temp, rh)
                    tw = compute_wet_bulb_temp(temp, rh)
                    eff_score, eff_label = evaporative_cooling_efficacy(temp, rh)
                    code = int(cur.get("weather_code", 0))
                    w_main, w_desc = WMO_LABELS.get(code, ("Clear", "clear sky"))
                    rows.append({
                        "District_ID": drow["District_ID"],
                        "District_Name": drow["District_Name"],
                        "State": drow.get("State", ""),
                        "Region": drow.get("Region", ""),
                        "Network_Tier": drow.get("Network_Tier", "Core Workbook"),
                        "Latitude": float(drow["Latitude"]),
                        "Longitude": float(drow["Longitude"]),
                        "Temperature_C": round(temp, 1),
                        "Humidity_Pct": round(rh, 0),
                        "Heat_Index_C": hi,
                        "Wet_Bulb_C": tw,
                        "Cooling_Efficacy": eff_score,
                        "Cooling_Zone": eff_label,
                        "Wind_kmh": round(float(cur.get("wind_speed_10m", 0.0)), 1),
                        "Clouds_Pct": round(float(cur.get("cloud_cover", 0.0)), 0),
                        "Rain_mm": round(float(cur.get("precipitation", 0.0)), 1),
                        "Pressure_hPa": round(float(cur.get("surface_pressure", 1010.0)), 0),
                        "Weather_Main": w_main,
                        "Weather_Desc": w_desc,
                        "Trigger_Tier": classify_heat_trigger(heat_index=hi),
                        "Source": "Open-Meteo Live",
                        "Timestamp": ts_str,
                    })
            self.last_source = "Open-Meteo Live"
            return pd.DataFrame(rows)
        except Exception as exc:
            logger.info("Open-Meteo batch unavailable (%s); trying fallback.", exc)

        # 2) Fallback: deterministic seasonal climatology using district May baselines
        self.last_source = "Climatology Baseline (API Unavailable)"
        return self._mock_all_districts(district_df)

    def get_district_forecast(
        self, lat: float, lon: float, city_name: str = "District", days: int = 7, base_tmax_may: float = 40.0, base_rh_may: float = 35.0
    ) -> tuple[pd.DataFrame, str]:
        """Fetch 7-day daily forecast via OpenWeather (if key), Open-Meteo, or climatology."""
        if not self.use_mock and self.api_key:
            try:
                resp = requests.get(
                    f"{OPENWEATHER_BASE_URL}/forecast",
                    params={"lat": lat, "lon": lon, "appid": self.api_key, "units": "metric", "cnt": min(days, 5) * 8},
                    timeout=8,
                )
                resp.raise_for_status()
                raw = resp.json().get("list", [])
                recs = []
                for item in raw:
                    dt = datetime.fromtimestamp(item["dt"])
                    t = float(item["main"]["temp"])
                    h = float(item["main"]["humidity"])
                    recs.append({
                        "Date": dt.date(),
                        "Temp_Max_C": t,
                        "Temp_Min_C": float(item["main"]["temp_min"]),
                        "Humidity_Pct": h,
                        "Heat_Index_C": compute_noaa_heat_index(t, h),
                        "Rain_mm": float(item.get("rain", {}).get("3h", 0.0)),
                        "Wind_kmh": round(float(item["wind"]["speed"]) * 3.6, 1),
                    })
                df = pd.DataFrame(recs).groupby("Date", as_index=False).agg(
                    Temp_Max_C=("Temp_Max_C", "max"),
                    Temp_Min_C=("Temp_Min_C", "min"),
                    Humidity_Pct=("Humidity_Pct", "mean"),
                    Heat_Index_C=("Heat_Index_C", "max"),
                    Rain_mm=("Rain_mm", "sum"),
                    Wind_kmh=("Wind_kmh", "mean"),
                )
                df["Date"] = pd.to_datetime(df["Date"])
                df["Trigger_Tier"] = df["Heat_Index_C"].apply(lambda x: classify_heat_trigger(heat_index=x))
                return df, "OpenWeather Live"
            except Exception as exc:
                logger.info("OpenWeather forecast unavailable (%s); trying Open-Meteo.", exc)

        if not self.use_mock:
            try:
                params = {
                    "latitude": round(float(lat), 4),
                    "longitude": round(float(lon), 4),
                    "daily": "temperature_2m_max,temperature_2m_min,apparent_temperature_max,precipitation_sum,relative_humidity_2m_mean,wind_speed_10m_max,weather_code",
                    "forecast_days": days,
                    "timezone": "Asia/Kolkata",
                }
                resp = requests.get(OPEN_METEO_BASE_URL, params=params, timeout=8)
                resp.raise_for_status()
                d = resp.json().get("daily", {})
                dates = pd.to_datetime(d.get("time", []))
                tmax = d.get("temperature_2m_max", [])
                tmin = d.get("temperature_2m_min", [])
                rh = d.get("relative_humidity_2m_mean", [])
                rain = d.get("precipitation_sum", [])
                wind = d.get("wind_speed_10m_max", [])
                codes = d.get("weather_code", [0] * len(dates))
                rows = []
                for i in range(len(dates)):
                    t_hi = float(tmax[i])
                    h = float(rh[i]) if i < len(rh) and rh[i] is not None else base_rh_may
                    hi = compute_noaa_heat_index(t_hi, h)
                    w_main, _ = WMO_LABELS.get(int(codes[i] or 0), ("Clear", ""))
                    rows.append({
                        "Date": dates[i],
                        "Temp_Max_C": round(t_hi, 1),
                        "Temp_Min_C": round(float(tmin[i]), 1),
                        "Humidity_Pct": round(h, 0),
                        "Heat_Index_C": hi,
                        "Rain_mm": round(float(rain[i] or 0.0), 1),
                        "Wind_kmh": round(float(wind[i] or 0.0), 1),
                        "Weather_Main": w_main,
                        "Trigger_Tier": classify_heat_trigger(heat_index=hi),
                    })
                return pd.DataFrame(rows), "Open-Meteo Live"
            except Exception as exc:
                logger.info("Open-Meteo forecast unavailable (%s); using climatology.", exc)

        # Climatology fallback
        month = datetime.now().month
        rng = np.random.default_rng(abs(hash(city_name)) % (2**31))
        seasonal_offset = 14.0 * np.cos((month - 5) * np.pi / 6.0) ** 2
        mean_tmax = base_tmax_may - seasonal_offset
        mean_rh = np.clip(base_rh_may + (28.0 if month in (7, 8, 9) else 8.0 if month in (12, 1) else 0.0), 18, 90)
        rows = []
        for day in range(days):
            dt = datetime.now().date() + timedelta(days=day)
            t_hi = float(mean_tmax + rng.normal(0, 1.4))
            t_lo = float(t_hi - rng.uniform(10.0, 13.5))
            h = float(np.clip(mean_rh + rng.normal(0, 5.0), 15, 92))
            hi = compute_noaa_heat_index(t_hi, h)
            rows.append({
                "Date": pd.to_datetime(dt),
                "Temp_Max_C": round(t_hi, 1),
                "Temp_Min_C": round(t_lo, 1),
                "Humidity_Pct": round(h, 0),
                "Heat_Index_C": hi,
                "Rain_mm": round(float(max(0.0, rng.normal(2.0 if month in (7, 8, 9) else 0.0, 2.5))), 1),
                "Wind_kmh": round(float(rng.uniform(6.0, 18.0)), 1),
                "Weather_Main": "Rain" if month in (7, 8) and rng.random() > 0.6 else "Clear",
                "Trigger_Tier": classify_heat_trigger(heat_index=hi),
            })
        return pd.DataFrame(rows), "Climatology Baseline"

    def _mock_all_districts(self, district_df: pd.DataFrame) -> pd.DataFrame:
        month = datetime.now().month
        seasonal_offset = 14.0 * np.cos((month - 5) * np.pi / 6.0) ** 2
        rows = []
        for idx, (_, drow) in enumerate(district_df.iterrows()):
            rng = np.random.default_rng(100 + idx * 17 + month)
            base_t = float(drow.get("Base_Tmax_May", 40.5))
            base_rh = float(drow.get("Base_RH_May", 32.0))
            temp = round(float(base_t - seasonal_offset + rng.normal(0.0, 1.5)), 1)
            rh = round(float(np.clip(base_rh + (28.0 if month in (7, 8, 9) else 10.0 if month in (12, 1) else 0.0) + rng.normal(0, 5.0), 15, 92)), 0)
            hi = compute_noaa_heat_index(temp, rh)
            tw = compute_wet_bulb_temp(temp, rh)
            eff_score, eff_label = evaporative_cooling_efficacy(temp, rh)
            rows.append({
                "District_ID": drow["District_ID"],
                "District_Name": drow["District_Name"],
                "State": drow.get("State", ""),
                "Region": drow.get("Region", ""),
                "Network_Tier": drow.get("Network_Tier", "Core Workbook"),
                "Latitude": float(drow["Latitude"]),
                "Longitude": float(drow["Longitude"]),
                "Temperature_C": temp,
                "Humidity_Pct": rh,
                "Heat_Index_C": hi,
                "Wet_Bulb_C": tw,
                "Cooling_Efficacy": eff_score,
                "Cooling_Zone": eff_label,
                "Wind_kmh": round(float(rng.uniform(7.0, 19.0)), 1),
                "Clouds_Pct": round(float(rng.uniform(5.0, 65.0)), 0),
                "Rain_mm": 0.0 if month not in (7, 8, 9) else round(float(rng.uniform(0.0, 6.0)), 1),
                "Pressure_hPa": round(float(rng.uniform(1004.0, 1018.0)), 0),
                "Weather_Main": "Clear" if month not in (7, 8) else "Clouds",
                "Weather_Desc": "seasonal climatology estimate",
                "Trigger_Tier": classify_heat_trigger(heat_index=hi),
                "Source": "Climatology Baseline",
                "Timestamp": datetime.now().strftime("%Y-%m-%d %H:%M"),
            })
        return pd.DataFrame(rows)
