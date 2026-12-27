"""Rule-based decision & action alert engine fusing climate, inventory, margin, and marketing signals."""

from __future__ import annotations

from typing import Any

import pandas as pd

from config import HEAT_TRIGGER_RULES


class DecisionEngine:
    """Synthesizes prioritized executive recommendations from live & historical KPIs."""

    def generate_action_alerts(
        self,
        live_weather_df: pd.DataFrame | None = None,
        inventory_snap: pd.DataFrame | None = None,
        blended_roas: float | None = None,
        gross_margin_pct: float | None = None,
        max_alerts: int = 8,
    ) -> list[dict[str, Any]]:
        alerts: list[dict[str, Any]] = []

        # 1. Live heatwave / amber triggers
        if live_weather_df is not None and not live_weather_df.empty:
            red_df = live_weather_df[live_weather_df["Trigger_Tier"] == "RED"]
            if not red_df.empty:
                names = ", ".join(red_df["District_Name"].head(4).tolist())
                alerts.append({
                    "severity": 1,
                    "title": f"Red Surge Trigger ({len(red_df)} district{'s' if len(red_df) > 1 else ''})",
                    "message": f"{names} crossed extreme heat-index threshold. {HEAT_TRIGGER_RULES['RED']['action']}",
                    "meta": f"Trigger: Live Weather · Peak HI {red_df['Heat_Index_C'].max():.1f}°C",
                    "color": HEAT_TRIGGER_RULES["RED"]["color"],
                    "bg": HEAT_TRIGGER_RULES["RED"]["bg"],
                })
            amber_df = live_weather_df[live_weather_df["Trigger_Tier"] == "AMBER"]
            if not amber_df.empty:
                names = ", ".join(amber_df["District_Name"].head(4).tolist())
                alerts.append({
                    "severity": 2,
                    "title": f"Amber Watch ({len(amber_df)} district{'s' if len(amber_df) > 1 else ''})",
                    "message": f"{names} entering pre-heatwave band. {HEAT_TRIGGER_RULES['AMBER']['action']}",
                    "meta": f"Trigger: Live Weather · Max HI {amber_df['Heat_Index_C'].max():.1f}°C",
                    "color": HEAT_TRIGGER_RULES["AMBER"]["color"],
                    "bg": HEAT_TRIGGER_RULES["AMBER"]["bg"],
                })

        # 2. Inventory stockout & overstock risks
        if inventory_snap is not None and not inventory_snap.empty and "Health_Status" in inventory_snap.columns:
            crit = inventory_snap[inventory_snap["Health_Status"] == "Critical Low"]
            if not crit.empty:
                top_names = ", ".join(sorted(crit["District_Name"].dropna().unique())[:3])
                alerts.append({
                    "severity": 1,
                    "title": f"Critical Stock Cover ({len(crit)} SKU-nodes)",
                    "message": f"Below 65% of dynamic target DOC in {top_names}. Trigger emergency rebalancing transfers immediately.",
                    "meta": "Module: Inventory Command · Rule DP-13",
                    "color": "#DC2626",
                    "bg": "#FEF2F2",
                })
            over = inventory_snap[inventory_snap["Health_Status"] == "Overstock"]
            if len(over) >= 5:
                locked_cr = float(over["Stock_Value_INR"].sum()) / 1e7
                alerts.append({
                    "severity": 3,
                    "title": f"Working Capital Optimization ({len(over)} overstock nodes)",
                    "message": f"₹{locked_cr:.2f} Cr sitting above 2.5× target Days of Cover. Reallocate surplus units to high-CII markets.",
                    "meta": "Module: Inventory Command · Working Capital",
                    "color": "#0284C7",
                    "bg": "#F0F9FF",
                })

        # 3. Gross margin & marketing efficiency signals
        if gross_margin_pct is not None:
            if gross_margin_pct < 24.0:
                alerts.append({
                    "severity": 2,
                    "title": "Gross Margin Compression",
                    "message": f"Blended gross margin is {gross_margin_pct:.1f}% (<24% guardrail). Push 90L/135L hero SKUs to lift mix.",
                    "meta": "Module: Financials & SKU Mix",
                    "color": "#D97706",
                    "bg": "#FFFBEB",
                })
            elif gross_margin_pct >= 27.0:
                alerts.append({
                    "severity": 4,
                    "title": "Healthy Margin Cushion",
                    "message": f"Blended gross margin at {gross_margin_pct:.1f}% supports selective dealer incentives in Wave 1 districts.",
                    "meta": "Module: Financials",
                    "color": "#059669",
                    "bg": "#ECFDF5",
                })

        if blended_roas is not None:
            if blended_roas >= 10.0:
                alerts.append({
                    "severity": 4,
                    "title": "High Marketing ROAS Headroom",
                    "message": f"Blended ROAS of {blended_roas:.1f}× indicates untapped demand headroom in top-CII districts during peak months.",
                    "meta": "Module: Heat-Trigger Marketing",
                    "color": "#059669",
                    "bg": "#ECFDF5",
                })
            elif blended_roas < 5.0:
                alerts.append({
                    "severity": 2,
                    "title": "Ad Efficiency Below Target",
                    "message": f"Blended ROAS is {blended_roas:.1f}× (<5.0× hurdle). Pause non-peak spend in humid/low-CII districts.",
                    "meta": "Module: Heat-Trigger Marketing",
                    "color": "#D97706",
                    "bg": "#FFFBEB",
                })

        if not alerts:
            alerts.append({
                "severity": 4,
                "title": "All Systems Nominal",
                "message": "No critical weather, stockout, or margin breaches detected for the current filter selection.",
                "meta": "Control Tower Health Check",
                "color": "#059669",
                "bg": "#ECFDF5",
            })

        alerts.sort(key=lambda a: a["severity"])
        return alerts[:max_alerts]
