"""Econometric heat elasticity estimator & constant-elasticity SKU pricing optimizer."""

from __future__ import annotations

import numpy as np
import pandas as pd
from sklearn.linear_model import Ridge

from utils.helpers import safe_div

# Benchmark consumer-durable own-price elasticities (negative values)
# Used transparently because historical ASP is fixed per SKU in the workbook.
DEFAULT_PRICE_ELASTICITIES: dict[str, float] = {
    "SKU_001": -1.35,  # Economy Personal Tower — most price-sensitive
    "SKU_002": -1.45,  # Mass Desert — competitive mass segment
    "SKU_003": -1.15,  # Heavy Desert — feature-driven mid-premium
    "SKU_004": -0.78,  # Institutional B2B — least price-sensitive
}


class ElasticityEngine:
    """Estimates empirical heat elasticity per SKU and optimizes SKU prices under demand elasticity."""

    def __init__(
        self,
        sku_df: pd.DataFrame,
        sales_df: pd.DataFrame,
        weather_df: pd.DataFrame | None = None,
    ):
        self.sku_df = sku_df.copy() if sku_df is not None else pd.DataFrame()
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.weather_df = weather_df.copy() if weather_df is not None else pd.DataFrame()

    def estimate_heat_elasticity(self) -> pd.DataFrame:
        """Empirically estimate demand response to Heat_Score per SKU via log-linear OLS."""
        if self.sales_df.empty or self.weather_df.empty or self.sku_df.empty:
            return pd.DataFrame()

        merged = self.sales_df.merge(
            self.weather_df[["Date_Key", "District_ID", "Heat_Score", "Temp_Anomaly", "Relative_Humidity"]],
            on=["Date_Key", "District_ID"],
            how="inner",
        )
        rows = []
        for _, srow in self.sku_df.iterrows():
            sku_id = srow["SKU_ID"]
            sub = merged[merged["SKU_ID"] == sku_id].copy()
            if len(sub) < 15:
                continue
            y = np.log1p(sub["Units_Sold"].clip(lower=0).astype(float).values)
            x_heat = np.log1p(sub["Heat_Score"].clip(lower=0).astype(float).values)
            x_rh = (sub["Relative_Humidity"].fillna(40.0).values - 40.0) / 100.0
            X = np.column_stack([x_heat, x_rh])
            model = Ridge(alpha=0.1).fit(X, y)
            heat_elast = float(model.coef_[0])
            rh_effect = float(model.coef_[1])
            r2 = float(model.score(X, y))
            rows.append({
                "SKU_ID": sku_id,
                "SKU_Name": srow.get("SKU_Name", sku_id),
                "Category": srow.get("Category", ""),
                "Heat_Elasticity": round(heat_elast, 3),
                "Humidity_Effect": round(rh_effect, 3),
                "Fit_R2": round(r2, 3),
                "ASP_Unique_Count": int(sub["ASP_INR"].nunique()) if "ASP_INR" in sub.columns else 1,
                "Assumed_Price_Elasticity": DEFAULT_PRICE_ELASTICITIES.get(sku_id, -1.2),
            })
        return pd.DataFrame(rows)

    def simulate_price_curve(
        self,
        sku_id: str,
        price_elasticity: float,
        discount_pct: float = 4.0,
        price_min_pct: float = -25.0,
        price_max_pct: float = 30.0,
        steps: int = 56,
    ) -> tuple[pd.DataFrame, dict[str, float]]:
        """Build constant-elasticity demand/revenue/profit curve Q(P) = Q0 * (P/P0)^eps."""
        if self.sku_df.empty:
            return pd.DataFrame(), {}
        srow = self.sku_df[self.sku_df["SKU_ID"] == sku_id]
        if srow.empty:
            return pd.DataFrame(), {}
        r = srow.iloc[0]
        p0 = float(r["ASP_INR"])
        cost = float(r["Unit_Cost_INR"])
        q0 = float(self.sales_df[self.sales_df["SKU_ID"] == sku_id]["Units_Sold"].sum()) if not self.sales_df.empty else 1000.0
        if q0 <= 0:
            q0 = 1000.0

        eps = min(-0.25, float(price_elasticity))  # ensure downward-sloping demand
        pct_grid = np.linspace(price_min_pct, price_max_pct, steps)
        net_factor = 1.0 - discount_pct / 100.0

        rows = []
        for pct in pct_grid:
            p = p0 * (1.0 + pct / 100.0)
            q = q0 * ((p / p0) ** eps)
            net_p = p * net_factor
            rev = q * net_p
            gm = q * (net_p - cost)
            gm_pct = safe_div(gm, rev) * 100.0
            rows.append({
                "Price_Change_Pct": round(float(pct), 1),
                "ASP_INR": round(p, 0),
                "Units": round(q, 0),
                "Net_Revenue_INR": round(rev, 0),
                "Gross_Profit_INR": round(gm, 0),
                "Gross_Margin_Pct": round(gm_pct, 1),
            })
        curve = pd.DataFrame(rows)
        opt_profit_row = curve.loc[curve["Gross_Profit_INR"].idxmax()]
        base_row = curve.iloc[(curve["Price_Change_Pct"].abs()).argmin()]
        summary = {
            "base_asp": p0,
            "opt_asp": float(opt_profit_row["ASP_INR"]),
            "opt_change_pct": float(opt_profit_row["Price_Change_Pct"]),
            "base_units": float(base_row["Units"]),
            "opt_units": float(opt_profit_row["Units"]),
            "base_profit_inr": float(base_row["Gross_Profit_INR"]),
            "opt_profit_inr": float(opt_profit_row["Gross_Profit_INR"]),
            "profit_uplift_inr": float(opt_profit_row["Gross_Profit_INR"] - base_row["Gross_Profit_INR"]),
            "opt_gm_pct": float(opt_profit_row["Gross_Margin_Pct"]),
        }
        return curve, summary
