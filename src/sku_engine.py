"""SKU portfolio unit economics, mix-gap tracking, and climate-aware SKU recommender."""

from __future__ import annotations

import pandas as pd

from utils.helpers import safe_div


class SKUEngine:
    """Evaluates SKU profitability and recommends hero SKUs for climate/segment contexts."""

    def __init__(self, sku_df: pd.DataFrame, sales_df: pd.DataFrame):
        self.sku_df = sku_df.copy() if sku_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()

    def build_sku_scorecard(self) -> pd.DataFrame:
        """Merge DIM_SKU specs with actual FACT_SALES volume, revenue, and margin contribution."""
        if self.sku_df.empty:
            return pd.DataFrame()
        card = self.sku_df.copy()
        if not self.sales_df.empty:
            agg = (
                self.sales_df.groupby("SKU_ID", as_index=False)
                .agg(
                    Units_Sold=("Units_Sold", "sum"),
                    Gross_Revenue_INR=("Gross_Revenue_INR", "sum"),
                    Net_Revenue_INR=("Net_Revenue_INR", "sum") if "Net_Revenue_INR" in self.sales_df.columns else ("Gross_Revenue_INR", "sum"),
                    Gross_Margin_INR=("Gross_Margin_INR", "sum") if "Gross_Margin_INR" in self.sales_df.columns else ("Gross_Revenue_INR", "sum"),
                )
            )
            card = card.merge(agg, on="SKU_ID", how="left")
        else:
            for c in ("Units_Sold", "Gross_Revenue_INR", "Net_Revenue_INR", "Gross_Margin_INR"):
                card[c] = 0.0

        card = card.fillna(0)
        tot_units = float(card["Units_Sold"].sum())
        tot_gm = float(card["Gross_Margin_INR"].sum())
        card["Actual_Volume_Mix_Pct"] = card["Units_Sold"].apply(lambda u: round(safe_div(u, tot_units) * 100.0, 1))
        card["Mix_Gap_Pct"] = (card["Actual_Volume_Mix_Pct"] - pd.to_numeric(card.get("Target_Volume_Mix_Pct", 25), errors="coerce").fillna(25)).round(1)
        card["Margin_Share_Pct"] = card["Gross_Margin_INR"].apply(lambda m: round(safe_div(m, tot_gm) * 100.0, 1))
        card["Unit_Margin_INR"] = (pd.to_numeric(card.get("ASP_INR", 0), errors="coerce") - pd.to_numeric(card.get("Unit_Cost_INR", 0), errors="coerce")).round(0)
        return card

    def recommend_skus(
        self,
        temperature_c: float,
        humidity_pct: float,
        segment: str = "Residential Mass",
        room_size_sqft: int = 250,
    ) -> pd.DataFrame:
        """Score and rank SKUs using climate physics, airflow throw, and customer segment."""
        if self.sku_df.empty:
            return pd.DataFrame()
        df = self.sku_df.copy()
        scores, reasons = [], []

        for _, r in df.iterrows():
            cap = float(r.get("Tank_Capacity_L", 60))
            throw_ft = float(r.get("Air_Throw_Ft", 40))
            watts = float(r.get("Power_Watts", 180))
            gm = float(r.get("Gross_Margin_Pct", 28))
            cat = str(r.get("Category", ""))

            s = 50.0
            notes = []

            # Segment alignment
            if segment == "Commercial / B2B" and ("Institutional" in cat or cap >= 90):
                s += 30; notes.append("Built for high-footfall commercial coverage")
            elif segment == "Apartment / Compact" and (cap <= 45 or watts <= 150):
                s += 28; notes.append("Low wattage & compact tower footprint")
            elif segment == "Large Home / Independent" and (60 <= cap <= 100):
                s += 26; notes.append("High tank endurance for large rooms")
            elif segment == "Residential Mass" and (50 <= cap <= 80):
                s += 25; notes.append("Sweet-spot desert cooler for value buyers")

            # Room size vs air throw
            ideal_throw = min(85.0, max(20.0, room_size_sqft / 7.5))
            throw_fit = max(0.0, 20.0 - abs(throw_ft - ideal_throw) * 0.45)
            s += throw_fit

            # Climate match
            if temperature_c >= 40 and humidity_pct <= 40:
                if cap >= 65:
                    s += 14; notes.append("Sustains overnight cooling in extreme dry heat")
            elif humidity_pct >= 60:
                if watts <= 160:
                    s += 12; notes.append("Focused airflow + lower power draw in humid weather")
                else:
                    s -= 8; notes.append("Use cross-ventilation in high humidity")

            # Margin tie-breaker
            s += (gm - 26.0) * 1.2
            scores.append(round(min(100.0, max(10.0, s)), 1))
            reasons.append("; ".join(notes) if notes else "Balanced capacity and efficiency")

        df["Fit_Score"] = scores
        df["Rationale"] = reasons
        return df.sort_values("Fit_Score", ascending=False).reset_index(drop=True)
