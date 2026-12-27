"""Financial P&L, waterfall bridge, working capital, and break-even analytics."""

from __future__ import annotations

import pandas as pd

from config import (
    DEFAULT_OPEX_PCT_OF_NET_REV,
    INITIAL_PILOT_INVESTMENT_CR,
    TRADE_DISCOUNT_PCT,
    WORKING_CAPITAL_PCT,
)
from utils.helpers import safe_div


class FinancialEngine:
    """Computes commercial P&L statements and unit-economic break-even metrics."""

    def __init__(
        self,
        sales_df: pd.DataFrame,
        marketing_df: pd.DataFrame | None = None,
        inventory_df: pd.DataFrame | None = None,
    ):
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.marketing_df = marketing_df.copy() if marketing_df is not None else pd.DataFrame()
        self.inventory_df = inventory_df.copy() if inventory_df is not None else pd.DataFrame()

    def get_financial_summary(
        self,
        opex_pct_of_net: float = DEFAULT_OPEX_PCT_OF_NET_REV,
        working_capital_pct: float = WORKING_CAPITAL_PCT,
        fixed_pilot_cr: float = INITIAL_PILOT_INVESTMENT_CR,
    ) -> dict[str, float]:
        """Compute full P&L cascade from filtered sales and marketing tables."""
        if self.sales_df.empty:
            return {
                "units_sold": 0.0,
                "gross_revenue": 0.0,
                "trade_discounts": 0.0,
                "net_revenue": 0.0,
                "cogs": 0.0,
                "gross_margin": 0.0,
                "gross_margin_pct": 0.0,
                "marketing_spend": 0.0,
                "contribution_margin": 0.0,
                "contribution_margin_pct": 0.0,
                "opex": 0.0,
                "ebitda": 0.0,
                "ebitda_pct": 0.0,
                "working_capital": 0.0,
                "roce_pct": 0.0,
                "breakeven_units": 0.0,
                "asp_blended": 0.0,
            }

        units = float(self.sales_df["Units_Sold"].sum())
        gross = float(self.sales_df["Gross_Revenue_INR"].sum())
        if "Net_Revenue_INR" in self.sales_df.columns:
            net = float(self.sales_df["Net_Revenue_INR"].sum())
        else:
            net = gross * (1.0 - TRADE_DISCOUNT_PCT)
        discounts = gross - net
        cogs = float(self.sales_df["COGS_INR"].sum()) if "COGS_INR" in self.sales_df.columns else net * 0.70
        gm = float(self.sales_df["Gross_Margin_INR"].sum()) if "Gross_Margin_INR" in self.sales_df.columns else net - cogs
        mkt = float(self.marketing_df["Spend_INR"].sum()) if (not self.marketing_df.empty and "Spend_INR" in self.marketing_df.columns) else net * 0.04
        cm = gm - mkt
        opex = net * float(opex_pct_of_net)
        ebitda = cm - opex
        wc = net * float(working_capital_pct)
        cap_employed = wc + fixed_pilot_cr * 1e7
        unit_cm = safe_div(cm, units, 1.0)
        fixed_pool = opex + fixed_pilot_cr * 1e7
        breakeven_units = safe_div(fixed_pool, max(1.0, unit_cm), 0.0)

        return {
            "units_sold": units,
            "gross_revenue": gross,
            "trade_discounts": discounts,
            "net_revenue": net,
            "cogs": cogs,
            "gross_margin": gm,
            "gross_margin_pct": safe_div(gm, net) * 100.0,
            "marketing_spend": mkt,
            "contribution_margin": cm,
            "contribution_margin_pct": safe_div(cm, net) * 100.0,
            "opex": opex,
            "ebitda": ebitda,
            "ebitda_pct": safe_div(ebitda, net) * 100.0,
            "working_capital": wc,
            "roce_pct": safe_div(ebitda, cap_employed) * 100.0,
            "breakeven_units": breakeven_units,
            "asp_blended": safe_div(gross, units, 10500.0),
        }

    def get_annual_pnl(self, date_df: pd.DataFrame, opex_pct_of_net: float = DEFAULT_OPEX_PCT_OF_NET_REV) -> pd.DataFrame:
        """Build Year-by-Year revenue, margin, marketing, and EBITDA summary."""
        if self.sales_df.empty or date_df.empty:
            return pd.DataFrame()
        s = self.sales_df.merge(date_df[["Date_Key", "Year"]], on="Date_Key", how="left")
        ann = s.groupby("Year", as_index=False).agg(
            Units_Sold=("Units_Sold", "sum"),
            Gross_Revenue_INR=("Gross_Revenue_INR", "sum"),
            Net_Revenue_INR=("Net_Revenue_INR", "sum"),
            COGS_INR=("COGS_INR", "sum"),
            Gross_Margin_INR=("Gross_Margin_INR", "sum"),
        )
        if not self.marketing_df.empty:
            m = self.marketing_df.merge(date_df[["Date_Key", "Year"]], on="Date_Key", how="left")
            m_ann = m.groupby("Year", as_index=False)["Spend_INR"].sum()
            ann = ann.merge(m_ann, on="Year", how="left")
        else:
            ann["Spend_INR"] = ann["Net_Revenue_INR"] * 0.04
        ann["Spend_INR"] = ann["Spend_INR"].fillna(0.0)
        ann["OpEx_INR"] = ann["Net_Revenue_INR"] * opex_pct_of_net
        ann["EBITDA_INR"] = ann["Gross_Margin_INR"] - ann["Spend_INR"] - ann["OpEx_INR"]
        ann["EBITDA_Margin_Pct"] = (ann["EBITDA_INR"] / ann["Net_Revenue_INR"].replace(0, pd.NA) * 100.0).round(2)
        ann["Gross_Margin_Pct"] = (ann["Gross_Margin_INR"] / ann["Net_Revenue_INR"].replace(0, pd.NA) * 100.0).round(2)
        return ann.sort_values("Year").reset_index(drop=True)
