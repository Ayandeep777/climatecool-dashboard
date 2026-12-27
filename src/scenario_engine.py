"""Multi-variable financial what-if scenario engine and Tornado sensitivity analyzer."""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from utils.helpers import safe_div


@dataclass
class ScenarioParams:
    volume_delta_pct: float = 0.0
    asp_delta_pct: float = 0.0
    cogs_delta_pct: float = 0.0
    marketing_delta_pct: float = 0.0
    opex_pct_of_net: float = 12.0
    working_capital_pct: float = 10.0


SCENARIO_PRESETS: dict[str, ScenarioParams] = {
    "Base Plan": ScenarioParams(0.0, 0.0, 0.0, 0.0, 12.0, 10.0),
    "Heatwave Bull (+25% Vol)": ScenarioParams(25.0, 3.0, 1.5, 15.0, 11.0, 9.5),
    "Early Monsoon Bear (-20% Vol)": ScenarioParams(-20.0, -4.0, 3.0, -10.0, 13.5, 11.5),
    "Premium Mix Push": ScenarioParams(8.0, 7.5, 2.0, 10.0, 12.0, 10.0),
}


class ScenarioEngine:
    """Evaluates P&L impacts under commercial, weather, and cost shocks."""

    @staticmethod
    def evaluate_pnl(base: dict[str, float], params: ScenarioParams, fixed_pilot_cr: float = 2.0) -> dict[str, float]:
        net_rev = base["net_revenue"] * (1.0 + params.volume_delta_pct / 100.0) * (1.0 + params.asp_delta_pct / 100.0)
        cogs = base["cogs"] * (1.0 + params.volume_delta_pct / 100.0) * (1.0 + params.cogs_delta_pct / 100.0)
        gm = net_rev - cogs
        mkt = base["marketing_spend"] * (1.0 + params.marketing_delta_pct / 100.0)
        cm = gm - mkt
        opex = net_rev * (params.opex_pct_of_net / 100.0)
        ebitda = cm - opex
        wc = net_rev * (params.working_capital_pct / 100.0)
        cap_employed = wc + fixed_pilot_cr * 1e7
        return {
            "net_revenue": net_rev,
            "cogs": cogs,
            "gross_margin": gm,
            "gross_margin_pct": safe_div(gm, net_rev) * 100.0,
            "marketing_spend": mkt,
            "contribution_margin": cm,
            "opex": opex,
            "ebitda": ebitda,
            "ebitda_pct": safe_div(ebitda, net_rev) * 100.0,
            "working_capital": wc,
            "roce_pct": safe_div(ebitda, cap_employed) * 100.0,
            "ebitda_delta": ebitda - base["ebitda"],
        }

    def tornado_sensitivity(self, base: dict[str, float], swing_pct: float = 10.0) -> pd.DataFrame:
        """Compute +/- swing_pct EBITDA sensitivity across core business drivers."""
        drivers = [
            ("Volume (±%)", "volume_delta_pct"),
            ("ASP / Price (±%)", "asp_delta_pct"),
            ("Unit COGS (±%)", "cogs_delta_pct"),
            ("Marketing Spend (±%)", "marketing_delta_pct"),
        ]
        base_ebitda = self.evaluate_pnl(base, ScenarioParams())["ebitda"]
        rows = []
        for label, field_name in drivers:
            p_low = ScenarioParams(**{field_name: -swing_pct})
            p_high = ScenarioParams(**{field_name: swing_pct})
            e_low = self.evaluate_pnl(base, p_low)["ebitda"]
            e_high = self.evaluate_pnl(base, p_high)["ebitda"]
            rows.append({
                "Driver": label.replace("±", f"±{swing_pct:.0f}"),
                "Downside_Delta_INR": e_low - base_ebitda,
                "Upside_Delta_INR": e_high - base_ebitda,
                "Spread_INR": abs(e_high - e_low),
            })
        return pd.DataFrame(rows).sort_values("Spread_INR", ascending=True).reset_index(drop=True)

    @staticmethod
    def project_3yr_plan(y1_cr: float = 20.0, y2_cr: float = 40.0, y3_cr: float = 70.0, ebitda_pct: float = 5.2, wc_pct: float = 10.0) -> pd.DataFrame:
        """Build 3-year ClimateCool strategic plan table."""
        rows = []
        for yr, rev_cr in zip(("Year 1 (FY27)", "Year 2 (FY28)", "Year 3 (FY29)"), (y1_cr, y2_cr, y3_cr)):
            ebitda_cr = rev_cr * (ebitda_pct / 100.0)
            wc_cr = rev_cr * (wc_pct / 100.0)
            rows.append({
                "Year": yr,
                "Planned_Revenue_Cr": round(rev_cr, 2),
                "Target_Units": int(round(rev_cr * 1e7 / 10500.0)),
                "Projected_EBITDA_Cr": round(ebitda_cr, 2),
                "Working_Capital_Cr": round(wc_cr, 2),
            })
        return pd.DataFrame(rows)
