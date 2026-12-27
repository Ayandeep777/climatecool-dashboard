"""Dealer network segmentation, credit exposure, and district coverage analytics."""

from __future__ import annotations

import pandas as pd


class DealerEngine:
    """Analyzes dealer tier mix, credit capacity, and state/district distribution."""

    def __init__(self, dealer_df: pd.DataFrame, district_df: pd.DataFrame | None = None):
        self.dealer_df = dealer_df.copy() if dealer_df is not None else pd.DataFrame()
        self.district_df = district_df.copy() if district_df is not None else pd.DataFrame()

    def get_dealer_tier_summary(self, district_id: str | None = None) -> pd.DataFrame:
        if self.dealer_df.empty:
            return pd.DataFrame()
        df = self.dealer_df if not district_id else self.dealer_df[self.dealer_df["District_ID"] == district_id]
        if df.empty:
            return pd.DataFrame()
        return (
            df.groupby("Dealer_Tier", as_index=False)
            .agg(
                Dealers=("Dealer_ID", "count"),
                Total_Credit_INR=("Credit_Limit_INR", "sum"),
                Avg_Credit_INR=("Credit_Limit_INR", "mean"),
            )
            .sort_values("Dealer_Tier")
            .reset_index(drop=True)
        )

    def get_district_coverage(self) -> pd.DataFrame:
        if self.dealer_df.empty:
            return pd.DataFrame()
        piv = pd.crosstab(self.dealer_df["District_ID"], self.dealer_df["Dealer_Tier"]).reset_index()
        for t in ("Tier A", "Tier B", "Tier C"):
            if t not in piv.columns:
                piv[t] = 0
        credit = self.dealer_df.groupby("District_ID", as_index=False).agg(
            Total_Dealers=("Dealer_ID", "count"),
            Total_Credit_INR=("Credit_Limit_INR", "sum"),
            Active_Dealers=("Active_Status", lambda s: int((s == "Active").sum())),
        )
        out = credit.merge(piv[["District_ID", "Tier A", "Tier B", "Tier C"]], on="District_ID", how="left")
        if not self.district_df.empty:
            dcols = [c for c in ("District_ID", "District_Name", "State", "CII_Score", "Pop_M") if c in self.district_df.columns]
            out = out.merge(self.district_df[dcols], on="District_ID", how="left")
            if "Pop_M" in out.columns:
                out["Dealers_Per_M_Pop"] = (out["Total_Dealers"] / out["Pop_M"].replace(0, pd.NA)).round(1)
        return out.sort_values("Total_Credit_INR", ascending=False).reset_index(drop=True)
