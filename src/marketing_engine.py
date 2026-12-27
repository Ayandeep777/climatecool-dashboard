"""Heat-trigger marketing analytics, elasticity scoring, and budget reallocation optimizer."""

from __future__ import annotations

import numpy as np
import pandas as pd

from config import HEAT_TRIGGER_RULES
from utils.helpers import classify_heat_trigger, safe_div


class MarketingEngine:
    """Evaluates campaign ROAS vs heat intensity and optimizes hyperlocal budget allocation."""

    def __init__(
        self,
        marketing_df: pd.DataFrame,
        weather_df: pd.DataFrame | None = None,
        district_df: pd.DataFrame | None = None,
    ):
        self.marketing_df = marketing_df.copy() if marketing_df is not None else pd.DataFrame()
        self.weather_df = weather_df.copy() if weather_df is not None else pd.DataFrame()
        self.district_df = district_df.copy() if district_df is not None else pd.DataFrame()

    def build_enriched_marketing(self) -> pd.DataFrame:
        """Join campaign metrics with district names and monthly weather Heat_Score."""
        if self.marketing_df.empty:
            return pd.DataFrame()
        df = self.marketing_df.copy()
        if not self.district_df.empty:
            dcols = [c for c in ("District_ID", "District_Name", "State", "CII_Score", "Modelled_TAM_Cr") if c in self.district_df.columns]
            df = df.merge(self.district_df[dcols], on="District_ID", how="left")
        if not self.weather_df.empty:
            wcols = [c for c in ("Date_Key", "District_ID", "Heat_Score", "Tmax_Observed", "Temp_Anomaly", "Relative_Humidity") if c in self.weather_df.columns]
            df = df.merge(self.weather_df[wcols], on=["Date_Key", "District_ID"], how="left")
        if "Heat_Score" in df.columns:
            df["Trigger_Tier"] = df["Heat_Score"].apply(lambda x: classify_heat_trigger(heat_score=x))
        else:
            df["Trigger_Tier"] = "NORMAL"
        return df

    def build_campaign_playbook(self, live_weather_df: pd.DataFrame | None = None) -> pd.DataFrame:
        """Create district-level tactical campaign playbook driven by live weather triggers."""
        if self.district_df.empty:
            return pd.DataFrame()
        base = self.district_df[["District_ID", "District_Name", "State", "CII_Score"]].copy()
        if not self.marketing_df.empty:
            agg = (
                self.marketing_df.groupby("District_ID", as_index=False)
                .agg(
                    Hist_Spend_INR=("Spend_INR", "sum"),
                    Hist_Attr_Rev_INR=("Attributed_Revenue_INR", "sum"),
                    Avg_ROAS=("ROAS", "mean"),
                    Avg_CTR=("CTR_Pct", "mean"),
                )
            )
            agg["Blended_ROAS"] = agg.apply(lambda r: round(safe_div(r["Hist_Attr_Rev_INR"], r["Hist_Spend_INR"]), 2), axis=1)
            base = base.merge(agg, on="District_ID", how="left")
        else:
            base["Blended_ROAS"] = 10.0

        if live_weather_df is not None and not live_weather_df.empty:
            wcols = [c for c in ("District_ID", "Temperature_C", "Heat_Index_C", "Trigger_Tier") if c in live_weather_df.columns]
            base = base.merge(live_weather_df[wcols], on="District_ID", how="left")
        else:
            base["Temperature_C"] = 36.0
            base["Heat_Index_C"] = 38.0
            base["Trigger_Tier"] = "WATCH"

        base["Trigger_Tier"] = base["Trigger_Tier"].fillna("NORMAL")
        base["Bid_Multiplier"] = base["Trigger_Tier"].apply(lambda t: HEAT_TRIGGER_RULES.get(t, HEAT_TRIGGER_RULES["NORMAL"])["ad_bid_multiplier"])

        channel_map = {
            "RED": "Search High-Intent (50%) · Meta Flash Ads (25%) · Dealer WhatsApp (25%)",
            "AMBER": "Search Geo-Fenced (40%) · Meta Reels (35%) · Dealer Co-op (25%)",
            "WATCH": "Meta Awareness (45%) · YouTube Vernacular (35%) · Search (20%)",
            "NORMAL": "B2B LinkedIn/Trade (40%) · Display Retargeting (35%) · Dealer CRM (25%)",
        }
        message_map = {
            "RED": "Beat the Heatwave Today — Same-Day Delivery & Cooling Guarantee",
            "AMBER": "40°C+ Ahead: Upgrade Before Peak Summer Stockouts",
            "WATCH": "Pre-Season Smart Buy — Low Power, Desert Cooling Power",
            "NORMAL": "Energy-Efficient Cooling for Homes, Offices & Warehouses",
        }
        base["Recommended_Channels"] = base["Trigger_Tier"].map(channel_map)
        base["Creative_Hook"] = base["Trigger_Tier"].map(message_map)
        return base.sort_values(["Bid_Multiplier", "CII_Score"], ascending=False).reset_index(drop=True)

    def optimize_budget(self, playbook_df: pd.DataFrame, total_budget_lakhs: float) -> pd.DataFrame:
        """Allocate monthly budget across districts weighted by CII × Bid Multiplier × ROAS^0.5."""
        if playbook_df.empty:
            return pd.DataFrame()
        df = playbook_df.copy()
        budget_inr = float(total_budget_lakhs) * 1e5
        roas = pd.to_numeric(df.get("Blended_ROAS", 8.0), errors="coerce").fillna(8.0).clip(lower=1.0)
        cii = pd.to_numeric(df.get("CII_Score", 50.0), errors="coerce").fillna(50.0).clip(lower=10.0)
        bid = pd.to_numeric(df.get("Bid_Multiplier", 1.0), errors="coerce").fillna(1.0)

        # Weight emphasizes heat-triggered high-CII markets with diminishing returns on ROAS
        raw_w = cii * (bid ** 1.35) * np.sqrt(roas)
        df["Budget_Share_Pct"] = np.round(raw_w / max(1e-9, raw_w.sum()) * 100.0, 2)
        df["Allocated_Budget_INR"] = np.round(budget_inr * raw_w / max(1e-9, raw_w.sum()), 0)
        # Concave diminishing returns factor so over-spending compresses marginal ROAS realistically
        saturation = np.clip(1.0 - 0.14 * np.log1p(df["Allocated_Budget_INR"] / 150000.0), 0.58, 1.05)
        df["Projected_ROAS"] = np.round(roas * saturation, 2)
        df["Projected_Revenue_INR"] = np.round(df["Allocated_Budget_INR"] * df["Projected_ROAS"], 0)
        return df.sort_values("Allocated_Budget_INR", ascending=False).reset_index(drop=True)
