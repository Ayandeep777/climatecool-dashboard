"""Inventory Command: dynamic DOC health, Amber/Red buffers, and inter-district rebalancing optimizer."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from config import PALETTE
from src.inventory_engine import InventoryEngine
from utils.helpers import df_to_csv_bytes, format_currency
from utils.ui import (
    render_chart,
    render_df,
    render_hero,
    render_kpi_card,
    render_provenance_badge,
    render_section_title,
    style_plotly_fig,
)


def render(app_data: dict[str, pd.DataFrame], live_weather_df: pd.DataFrame) -> None:
    inv_df = app_data.get("FACT_INVENTORY", pd.DataFrame())
    dist_df = app_data.get("DIM_DISTRICT", pd.DataFrame())
    sku_df = app_data.get("DIM_SKU", pd.DataFrame())
    weather_df = app_data.get("FACT_WEATHER", pd.DataFrame())

    render_hero(
        "Inventory & Supply Chain Command",
        "Dynamic safety-stock buffers (+15% Amber / +30% Red), District × SKU Days-of-Cover heatmap, and automated inter-district rebalancing optimizer.",
        pills=["Dynamic Trigger Buffers (DP-13)", "Rebalancing Optimizer"],
    )

    if inv_df.empty:
        st.info("No inventory records match the current filters.")
        return

    c_cfg1, c_cfg2 = st.columns(2)
    base_doc = c_cfg1.slider("Base Target Safety Stock (Days of Cover)", 15, 75, 30, 5, key="inv_base_doc")
    freight_rate = c_cfg2.slider("Road Freight Rate (₹ / unit-km, LP Solver)", 0.8, 3.5, 1.65, 0.05, key="inv_freight_rate")
    eng = InventoryEngine(inv_df, dist_df, sku_df, weather_df)
    snap = eng.get_latest_snapshot(live_weather_df=live_weather_df, base_safety_doc=float(base_doc))
    transfers, lp_stats = eng.optimize_rebalancing_lp(snap, freight_rate_per_unit_km=freight_rate)

    tot_stock_units = int(snap["Closing_Stock"].sum())
    tot_stock_val = float(snap["Stock_Value_INR"].sum())
    avg_doc = float(snap["Days_Of_Cover"].mean())
    crit_cnt = int((snap["Health_Status"] == "Critical Low").sum())
    over_cnt = int((snap["Health_Status"] == "Overstock").sum())
    total_transfer_units = int(lp_stats["total_units"])

    k1, k2, k3, k4, k5 = st.columns(5)
    with k1:
        render_kpi_card("Closing Stock", f"{tot_stock_units:,}", f"{format_currency(tot_stock_val)}", accent_color=PALETTE["primary"])
    with k2:
        render_kpi_card("Avg Days of Cover", f"{avg_doc:.1f} d", f"Target base: {base_doc} d", accent_color=PALETTE["teal"])
    with k3:
        render_kpi_card("Critical Low Nodes", str(crit_cnt), "<65% target DOC", delta_kind="negative" if crit_cnt else "positive", accent_color=PALETTE["red"] if crit_cnt else PALETTE["emerald"])
    with k4:
        render_kpi_card("Overstock Nodes", str(over_cnt), ">2.5× target DOC", delta_kind="neutral", accent_color=PALETTE["amber"])
    with k5:
        render_kpi_card("Suggested Transfers", f"{total_transfer_units:,} u", f"{len(transfers)} routes", accent_color=PALETTE["violet"])

    st.write("")
    left, right = st.columns([1.35, 1.0], gap="medium")
    with left:
        render_section_title("🔥 District × SKU Days of Cover Heatmap")
        hm_df = snap.pivot_table(index="District_Name", columns="SKU_ID", values="Days_Of_Cover", aggfunc="mean")
        if not hm_df.empty:
            fig_hm = px.imshow(
                hm_df.round(1), text_auto=True, aspect="auto",
                color_continuous_scale="RdYlGn", zmin=10, zmax=120,
                labels=dict(color="DOC (Days)"),
            )
            style_plotly_fig(fig_hm, height=400)
            render_chart(fig_hm, key="inv_doc_hm")

    with right:
        render_section_title("🚦 Inventory Health Distribution")
        hc = snap["Health_Status"].value_counts().reset_index()
        hc.columns = ["Status", "Nodes"]
        fig_hc = px.pie(
            hc, values="Nodes", names="Status", hole=0.55,
            color="Status",
            color_discrete_map={
                "Healthy": PALETTE["emerald"],
                "Reorder Now": PALETTE["amber"],
                "Critical Low": PALETTE["red"],
                "Overstock": PALETTE["cyan"],
            },
        )
        fig_hc.update_traces(textinfo="percent+value")
        style_plotly_fig(fig_hc, height=400)
        render_chart(fig_hc, key="inv_health_pie")

    # Inbound / Transfers / Sales monthly flow
    render_section_title("🔄 Monthly Supply Chain Flow (Inbound vs. Sales vs. Closing Stock)")
    flow = inv_df.groupby("Date_Key", as_index=False).agg(
        Inbound_Shipments=("Inbound_Shipments", "sum"),
        Units_Sold=("Units_Sold", "sum"),
        Closing_Stock=("Closing_Stock", "sum"),
    )
    flow["Date"] = pd.to_datetime(flow["Date_Key"].astype(str), format="%Y%m%d", errors="coerce")
    flow = flow.sort_values("Date")
    fig_fl = px.line(
        flow, x="Date", y=["Inbound_Shipments", "Units_Sold", "Closing_Stock"],
        color_discrete_sequence=[PALETTE["primary"], PALETTE["emerald"], PALETTE["amber"]],
        labels={"value": "Units", "variable": "Metric"},
    )
    style_plotly_fig(fig_fl, height=280)
    render_chart(fig_fl, key="inv_flow_ts")

    # Rebalancing Optimizer
    hl, hr = st.columns([3, 1])
    with hl:
        render_section_title("🚚 Freight-Optimal Inter-District Rebalancing (SciPy HiGHS LP)")
    if not transfers.empty:
        lp1, lp2, lp3, lp4 = st.columns(4)
        lp1.metric("Solver Engine", lp_stats["solver"])
        lp2.metric("Optimal Freight Cost", format_currency(lp_stats["total_freight_inr"]))
        lp3.metric("Avg Road Haul", f"{lp_stats['avg_dist_km']:.0f} km")
        lp4.metric("Est. Savings vs Spot", format_currency(lp_stats["est_spot_savings_inr"]))
        with hr:
            st.download_button(
                "⬇ Export LP Transfer CSV",
                data=df_to_csv_bytes(transfers),
                file_name="climatecool_lp_rebalancing_plan.csv",
                mime="text/csv",
                width="stretch",
            )
        render_df(
            transfers,
            height=300,
            column_config={
                "Freight_INR": st.column_config.NumberColumn("Freight (₹)", format="₹%,.0f"),
                "Road_Dist_km": st.column_config.NumberColumn("Dist (km)", format="%.0f km"),
                "Stock_Value_INR": st.column_config.NumberColumn("Stock Value", format="₹%,.0f"),
            },
        )
    else:
        st.success("No inter-district rebalancing transfers needed under current target DOC and heat triggers.")

    with st.expander("📦 Full Latest District-SKU Inventory Snapshot"):
        cols = [
            c for c in [
                "District_Name", "State", "SKU_ID", "SKU_Name", "Closing_Stock", "Target_Stock",
                "Stock_Gap_Units", "Days_Of_Cover", "Target_DOC", "Trigger_Tier", "Buffer_Pct", "Health_Status", "Stock_Value_INR",
            ] if c in snap.columns
        ]
        st.download_button(
            "⬇ Export Full Snapshot CSV",
            data=df_to_csv_bytes(snap[cols]),
            file_name="climatecool_inventory_snapshot.csv",
            mime="text/csv",
        )
        render_df(snap[cols], height=340)

    render_provenance_badge(
        "Dynamic safety-stock triggers follow DP-13 (Amber +15%, Red +30%). Rebalancing optimizer matches surplus donor nodes against deficit nodes by SKU and prioritizes same-state/Red-trigger routes."
    )
