"""Climate intelligence scoring, interactive CII weight simulator, and anomaly analytics."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.weather_api import evaporative_cooling_efficacy


class ClimateEngine:
    """Computes composite Heat Scores, dynamic CII re-rankings, and seasonal profiles."""

    def __init__(self, weather_df: pd.DataFrame | None = None, district_df: pd.DataFrame | None = None):
        self.weather_df = weather_df.copy() if weather_df is not None else pd.DataFrame()
        self.district_df = district_df.copy() if district_df is not None else pd.DataFrame()

    @staticmethod
    def calculate_heat_score(tmax: float, tmin: float, humidity: float, heatwave_days: float = 0) -> float:
        """Calculate composite heat score (0-100) tailored for evaporative cooler demand."""
        temp_component = np.clip((tmax - 25.0) / 20.0, 0.0, 1.0)
        # Evaporative coolers peak in hot-dry conditions; very high humidity dampens effectiveness
        dryness_boost = np.clip((75.0 - humidity) / 55.0, 0.0, 1.0)
        heatwave_component = np.clip(heatwave_days / 10.0, 0.0, 1.0)
        night_stress = np.clip((tmin - 20.0) / 14.0, 0.0, 1.0)
        raw = (0.45 * temp_component + 0.25 * dryness_boost + 0.20 * heatwave_component + 0.10 * night_stress) * 100.0
        return round(float(np.clip(raw, 0.0, 100.0)), 1)

    def simulate_cii(
        self,
        w_heat: float = 0.30,
        w_humidity: float = 0.20,
        w_urban: float = 0.20,
        w_dist: float = 0.15,
        w_ac_gap: float = 0.15,
    ) -> pd.DataFrame:
        """Re-compute Climate Intelligence Index and wave tiers from custom factor weights."""
        if self.district_df.empty:
            return pd.DataFrame()
        df = self.district_df.copy()

        total_w = max(1e-6, w_heat + w_humidity + w_urban + w_dist + w_ac_gap)
        wn = [w_heat / total_w, w_humidity / total_w, w_urban / total_w, w_dist / total_w, w_ac_gap / total_w]

        factor_cols = [
            "Heat_Intensity_Score",
            "Humidity_Suitability_Score",
            "Urban_Households_Score",
            "Dist_Readiness",
            "AC_Gap",
        ]
        # Safe fallbacks if custom workbook omits some optional columns
        for col in factor_cols:
            if col not in df.columns:
                df[col] = 50.0
            df[col] = pd.to_numeric(df[col], errors="coerce").fillna(df[col].median() if df[col].notna().any() else 50.0)

        sim_score = sum(df[c] * w for c, w in zip(factor_cols, wn))
        df["Simulated_CII"] = np.round(sim_score, 2)
        df["Baseline_CII"] = pd.to_numeric(df.get("CII_Score", df["Simulated_CII"]), errors="coerce").fillna(df["Simulated_CII"])
        df["Baseline_Rank"] = df["Baseline_CII"].rank(ascending=False, method="min").astype(int)
        df["Simulated_Rank"] = df["Simulated_CII"].rank(ascending=False, method="min").astype(int)
        df["Rank_Shift"] = df["Baseline_Rank"] - df["Simulated_Rank"]  # positive = moved up

        def _wave(rank: int) -> str:
            if rank <= 5:
                return "Wave 1 · Core Launch"
            if rank <= 12:
                return "Wave 2 · Scale-Up"
            return "Wave 3 · Selective"

        df["Launch_Wave"] = df["Simulated_Rank"].apply(_wave)
        df["Sim_Category"] = pd.cut(
            df["Simulated_CII"],
            bins=[-0.1, 49.99, 64.99, 100.1],
            labels=["Low", "Medium", "High"],
        ).astype(str)

        # Cooling efficacy using May peak baseline
        if "Base_Tmax_May" in df.columns and "Base_RH_May" in df.columns:
            eff = [
                evaporative_cooling_efficacy(float(t), float(h))
                for t, h in zip(df["Base_Tmax_May"].fillna(40), df["Base_RH_May"].fillna(35))
            ]
            df["Cooling_Efficacy"] = [e[0] for e in eff]
            df["Cooling_Zone"] = [e[1] for e in eff]

        return df.sort_values("Simulated_Rank").reset_index(drop=True)

    def build_anomaly_matrix(self, year: int | None = None) -> pd.DataFrame:
        """Return District x Month pivot of temperature anomalies (°C)."""
        if self.weather_df.empty or self.district_df.empty:
            return pd.DataFrame()
        wf = self.weather_df.copy()
        if "Date" not in wf.columns:
            wf["Date"] = pd.to_datetime(wf["Date_Key"].astype(str), format="%Y%m%d", errors="coerce")
        if year is not None:
            wf = wf[wf["Date"].dt.year == year]
        if wf.empty:
            return pd.DataFrame()
        wf["Month_Label"] = wf["Date"].dt.strftime("%b")
        wf["Month_Num"] = wf["Date"].dt.month
        merged = wf.merge(self.district_df[["District_ID", "District_Name"]], on="District_ID", how="left")
        pivot = merged.pivot_table(
            index="District_Name", columns="Month_Num", values="Temp_Anomaly", aggfunc="mean"
        )
        month_names = {1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
                       7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec"}
        pivot.columns = [month_names.get(int(c), str(c)) for c in pivot.columns]
        return pivot.round(2)

    def get_latest_weather_summary(self) -> pd.DataFrame:
        """Return most recent historical weather row per district."""
        if self.weather_df.empty:
            return pd.DataFrame()
        wf = self.weather_df.copy()
        if "Date_Key" in wf.columns:
            idx = wf.groupby("District_ID")["Date_Key"].idxmax()
            return wf.loc[idx].reset_index(drop=True)
        return wf
