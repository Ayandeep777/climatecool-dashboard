"""Executive Control Tower overview page."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from plotly.subplots import make_subplots

from config import HEAT_TRIGGER_RULES, PALETTE
from src.decision_engine import DecisionEngine
from src.financial_engine import FinancialEngine
from src.inventory_engine import InventoryEngine
from utils.helpers import compute_yoy_delta, df_to_csv_bytes, format_currency, format_number, safe_div
from utils.ui import (
    render_alert_card,
    render_chart,
    render_df,
    render_hero,
    render_kpi_card,
    render_provenance_badge,
    render_section_title,
    style_plotly_fig,
)


def render(
    app_data: dict[str, pd.DataFrame],
    raw_data: dict[str, pd.DataFrame],
    live_weather_df: pd.DataFrame,
    weather_source: str,
) -> None:
    district_df = app_data.get("DIM_DISTRICT", pd.DataFrame())
    sales_df = app_data.get("FACT_SALES", pd.DataFrame())
    weather_df = app_data.get("FACT_WEATHER", pd.DataFrame())
    mkt_df = app_data.get("FACT_MARKETING", pd.DataFrame())
    inv_df = app_data.get("FACT_INVENTORY", pd.DataFrame())
    sku_df = app_data.get("DIM_SKU", pd.DataFrame())
    date_df = app_data.get("DIM_DATE", pd.DataFrame())

    red_cnt = int((live_weather_df["Trigger_Tier"] == "RED").sum()) if not live_weather_df.empty else 0
    amber_cnt = int((live_weather_df["Trigger_Tier"] == "AMBER").sum()) if not live_weather_df.empty else 0
    pills = [
        f"Weather: {weather_source}",
        f"{len(district_df)} Active Districts",
        f"Red: {red_cnt} · Amber: {amber_cnt}",
    ]
    render_hero(
        "Climate-to-Commerce Control Tower",
        "Real-time heat signals fused with commercial sales, demand ML, inventory buffers, and hyperlocal marketing across North India.",
        pills=pills,
    )

    # Financial & KPI computation
    fin = FinancialEngine(sales_df, mkt_df, inv_df).get_financial_summary()
    total_spend = float(mkt_df["Spend_INR"].sum()) if not mkt_df.empty and "Spend_INR" in mkt_df.columns else 0.0
    total_attr_rev = float(mkt_df["Attributed_Revenue_INR"].sum()) if not mkt_df.empty and "Attributed_Revenue_INR" in mkt_df.columns else 0.0
    blended_roas = safe_div(total_attr_rev, total_spend)

    inv_snap = InventoryEngine(inv_df, district_df, sku_df, weather_df).get_latest_snapshot(live_weather_df)
    crit_nodes = int((inv_snap["Health_Status"] == "Critical Low").sum()) if not inv_snap.empty else 0
    avg_doc = float(inv_snap["Days_Of_Cover"].mean()) if not inv_snap.empty else 0.0

    # YoY comparison (latest selected year vs previous year in full dataset)
    yoy_rev_delta, yoy_units_delta = None, None
    raw_sales = raw_data.get("FACT_SALES", pd.DataFrame())
    raw_dates = raw_data.get("DIM_DATE", pd.DataFrame())
    if not sales_df.empty and not raw_dates.empty and not date_df.empty:
        sel_years = sorted(date_df["Year"].dropna().unique())
        if sel_years:
            cur_yr = int(sel_years[-1])
            prev_yr = cur_yr - 1
            rs = raw_sales.merge(raw_dates[["Date_Key", "Year"]], on="Date_Key", how="left")
            if not district_df.empty:
                rs = rs[rs["District_ID"].isin(district_df["District_ID"])]
            if not sku_df.empty:
                rs = rs[rs["SKU_ID"].isin(sku_df["SKU_ID"])]
            cur_r = rs[rs["Year"] == cur_yr]
            prv_r = rs[rs["Year"] == prev_yr]
            if not prv_r.empty:
                yoy_rev_delta = compute_yoy_delta(cur_r["Gross_Revenue_INR"].sum(), prv_r["Gross_Revenue_INR"].sum())
                yoy_units_delta = compute_yoy_delta(cur_r["Units_Sold"].sum(), prv_r["Units_Sold"].sum())

    peak_hi = float(live_weather_df["Heat_Index_C"].max()) if not live_weather_df.empty else 0.0
    avg_hi = float(live_weather_df["Heat_Index_C"].mean()) if not live_weather_df.empty else 0.0

    # KPI Row
    c1, c2, c3, c4, c5, c6 = st.columns(6)
    with c1:
        render_kpi_card(
            "Gross Revenue",
            format_currency(fin["gross_revenue"]),
            delta_text=f"{yoy_rev_delta:+.1f}% YoY" if yoy_rev_delta is not None else "Filtered",
            delta_kind="positive" if (yoy_rev_delta or 0) >= 0 else "negative",
            accent_color=PALETTE["primary"],
        )
    with c2:
        render_kpi_card(
            "Gross Margin",
            f"{fin['gross_margin_pct']:.1f}%",
            delta_text=format_currency(fin["gross_margin"]),
            delta_kind="positive" if fin["gross_margin_pct"] >= 26 else "neutral",
            accent_color=PALETTE["emerald"],
        )
    with c3:
        render_kpi_card(
            "Units Sold",
            format_number(fin["units_sold"]),
            delta_text=f"{yoy_units_delta:+.1f}% YoY" if yoy_units_delta is not None else "Total",
            delta_kind="positive" if (yoy_units_delta or 0) >= 0 else "negative",
            accent_color=PALETTE["teal"],
        )
    with c4:
        render_kpi_card(
            "Blended ROAS",
            f"{blended_roas:.2f}×",
            delta_text=f"Spend {format_currency(total_spend)}",
            delta_kind="positive" if blended_roas >= 8 else "neutral",
            accent_color=PALETTE["violet"],
        )
    with c5:
        render_kpi_card(
            "Avg / Peak Heat Index",
            f"{avg_hi:.1f}°C",
            delta_text=f"Peak {peak_hi:.1f}°C",
            delta_kind="negative" if peak_hi >= 43 else "neutral",
            accent_color=PALETTE["red"] if peak_hi >= 43 else PALETTE["amber"],
        )
    with c6:
        render_kpi_card(
            "Avg Cover (DOC)",
            f"{avg_doc:.0f} d",
            delta_text=f"{crit_nodes} critical nodes",
            delta_kind="negative" if crit_nodes > 0 else "positive",
            accent_color=PALETTE["red"] if crit_nodes > 0 else PALETTE["cyan"],
        )

    st.write("")

    # Map + Action Center
    left, right = st.columns([1.45, 1.0], gap="medium")

    with left:
        render_section_title("🗺️ Live India Control Tower Map")
        if not district_df.empty and {"Latitude", "Longitude"}.issubset(district_df.columns):
            map_metric = st.radio(
                "Color map by",
                ["Live Heat Index (°C)", "CII Score", "Gross Revenue (₹)", "Modelled TAM (₹ Cr)"],
                horizontal=True,
                label_visibility="collapsed",
                key="ct_map_metric",
            )
            geo = district_df.copy()
            if not sales_df.empty:
                sr = sales_df.groupby("District_ID", as_index=False).agg(
                    Gross_Revenue_INR=("Gross_Revenue_INR", "sum"),
                    Units_Sold=("Units_Sold", "sum"),
                )
                geo = geo.merge(sr, on="District_ID", how="left")
            else:
                geo["Gross_Revenue_INR"] = 0.0
                geo["Units_Sold"] = 0.0
            if not live_weather_df.empty:
                wcols = ["District_ID", "Temperature_C", "Humidity_Pct", "Heat_Index_C", "Trigger_Tier", "Cooling_Zone"]
                geo = geo.merge(live_weather_df[[c for c in wcols if c in live_weather_df.columns]], on="District_ID", how="left")
            else:
                geo["Temperature_C"] = 32.0
                geo["Humidity_Pct"] = 40.0
                geo["Heat_Index_C"] = 34.0
                geo["Trigger_Tier"] = "NORMAL"

            geo["Gross_Revenue_INR"] = geo["Gross_Revenue_INR"].fillna(0.0)
            geo["Units_Sold"] = geo["Units_Sold"].fillna(0.0)
            geo["Size_Val"] = geo["Gross_Revenue_INR"].clip(lower=100000.0)

            color_col, color_scale = {
                "Live Heat Index (°C)": ("Heat_Index_C", "YlOrRd"),
                "CII Score": ("CII_Score", "Blues"),
                "Gross Revenue (₹)": ("Gross_Revenue_INR", "Teal"),
                "Modelled TAM (₹ Cr)": ("Modelled_TAM_Cr", "Viridis"),
            }[map_metric]

            fig_map = px.scatter_map(
                geo,
                lat="Latitude",
                lon="Longitude",
                size="Size_Val",
                color=color_col,
                hover_name="District_Name",
                hover_data={
                    "State": True,
                    "CII_Score": ":.1f",
                    "Heat_Index_C": ":.1f",
                    "Temperature_C": ":.1f",
                    "Humidity_Pct": ":.0f",
                    "Trigger_Tier": True,
                    "Gross_Revenue_INR": ":,.0f",
                    "Modelled_TAM_Cr": ":.1f",
                    "Size_Val": False,
                    "Latitude": False,
                    "Longitude": False,
                },
                color_continuous_scale=color_scale,
                size_max=26,
                zoom=3.8,
                center=dict(lat=22.6, lon=79.0),
                map_style="carto-positron",
            )
            fig_map.update_layout(
                height=395,
                margin=dict(l=0, r=0, t=6, b=0),
                paper_bgcolor="rgba(0,0,0,0)",
                coloraxis_colorbar=dict(title=map_metric, thickness=12, len=0.72),
            )
            render_chart(fig_map, key="ct_india_map")
        else:
            st.info("Latitude/Longitude columns are required to render the geographic control tower.")

    with right:
        render_section_title("⚡ Executive Action Center")
        alerts = DecisionEngine().generate_action_alerts(
            live_weather_df=live_weather_df,
            inventory_snap=inv_snap,
            blended_roas=blended_roas if total_spend > 0 else None,
            gross_margin_pct=fin["gross_margin_pct"] if fin["net_revenue"] > 0 else None,
        )
        for a in alerts:
            render_alert_card(a["title"], a["message"], a["meta"], a["color"], a["bg"])

        # Trigger tier mini breakdown
        if not live_weather_df.empty:
            t_counts = live_weather_df["Trigger_Tier"].value_counts()
            cols = st.columns(4)
            for col, tier in zip(cols, ("RED", "AMBER", "WATCH", "NORMAL")):
                rule = HEAT_TRIGGER_RULES[tier]
                col.markdown(
                    f"""
                    <div style="text-align:center;background:{rule['bg']};border:1px solid {rule['color']}35;
                    border-radius:10px;padding:0.5rem 0.3rem;margin-top:0.4rem;">
                      <div style="font-size:1.15rem;font-weight:700;color:{rule['color']};">{int(t_counts.get(tier, 0))}</div>
                      <div style="font-size:0.68rem;font-weight:600;color:{rule['color']};text-transform:uppercase;">{rule['label']}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

    # Trend & Mix Charts
    t_left, t_right = st.columns([1.45, 1.0], gap="medium")

    with t_left:
        render_section_title("📈 Revenue & Heat Score Synchrony")
        if not sales_df.empty:
            rev_ts = sales_df.groupby("Date_Key", as_index=False).agg(
                Gross_Revenue_Cr=("Gross_Revenue_INR", lambda s: s.sum() / 1e7),
                Units_Sold=("Units_Sold", "sum"),
            )
            rev_ts["Date"] = pd.to_datetime(rev_ts["Date_Key"].astype(str), format="%Y%m%d", errors="coerce")
            if not weather_df.empty and "Heat_Score" in weather_df.columns:
                w_ts = weather_df.groupby("Date_Key", as_index=False)["Heat_Score"].mean()
                rev_ts = rev_ts.merge(w_ts, on="Date_Key", how="left")
            rev_ts = rev_ts.sort_values("Date")

            fig_ts = make_subplots(specs=[[{"secondary_y": True}]])
            fig_ts.add_trace(
                go.Bar(
                    x=rev_ts["Date"], y=rev_ts["Gross_Revenue_Cr"],
                    name="Gross Revenue (₹ Cr)", marker_color=PALETTE["primary"], opacity=0.82,
                ),
                secondary_y=False,
            )
            if "Heat_Score" in rev_ts.columns:
                fig_ts.add_trace(
                    go.Scatter(
                        x=rev_ts["Date"], y=rev_ts["Heat_Score"],
                        name="Avg Heat Score (0–100)", mode="lines+markers",
                        line=dict(color=PALETTE["red"], width=2.4), marker=dict(size=5),
                    ),
                    secondary_y=True,
                )
            fig_ts.update_yaxes(title_text="Revenue (₹ Cr)", secondary_y=False)
            fig_ts.update_yaxes(title_text="Heat Score", range=[0, 105], secondary_y=True, showgrid=False)
            style_plotly_fig(fig_ts, height=340)
            render_chart(fig_ts, key="ct_rev_heat_ts")
        else:
            st.info("No sales records match the current filter selection.")

    with t_right:
        render_section_title("🧩 SKU Revenue Mix")
        if not sales_df.empty:
            sku_mix = sales_df.groupby("SKU_ID", as_index=False).agg(
                Gross_Revenue_INR=("Gross_Revenue_INR", "sum"),
                Units_Sold=("Units_Sold", "sum"),
            )
            if not sku_df.empty and "SKU_Name" in sku_df.columns:
                sku_mix = sku_mix.merge(sku_df[["SKU_ID", "SKU_Name"]], on="SKU_ID", how="left")
                sku_mix["Label"] = sku_mix["SKU_Name"].str.replace("ClimateCool ", "", regex=False)
            else:
                sku_mix["Label"] = sku_mix["SKU_ID"]
            fig_pie = px.pie(
                sku_mix, values="Gross_Revenue_INR", names="Label", hole=0.58,
                color_discrete_sequence=[PALETTE["primary"], PALETTE["teal"], PALETTE["amber"], PALETTE["violet"]],
            )
            fig_pie.update_traces(textposition="outside", textinfo="percent+label", pull=[0.02] * len(sku_mix))
            style_plotly_fig(fig_pie, height=340)
            fig_pie.update_layout(showlegend=False)
            render_chart(fig_pie, key="ct_sku_donut")
        else:
            st.info("No SKU mix data available.")

    # District Scorecard Leaderboard + Export
    head_l, head_r = st.columns([3, 1])
    with head_l:
        render_section_title("🏆 District Performance & Live Climate Leaderboard")
    if not district_df.empty:
        board = district_df[[c for c in ["District_ID", "District_Name", "State", "Region", "Network_Tier", "CII_Score", "CII_Category", "Modelled_TAM_Cr"] if c in district_df.columns]].copy()
        if not sales_df.empty:
            sr = sales_df.groupby("District_ID", as_index=False).agg(
                Units_Sold=("Units_Sold", "sum"),
                Gross_Revenue_INR=("Gross_Revenue_INR", "sum"),
                Gross_Margin_INR=("Gross_Margin_INR", "sum"),
            )
            sr["GM_Pct"] = (sr["Gross_Margin_INR"] / sr["Gross_Revenue_INR"].replace(0, pd.NA) * 100.0).round(1)
            board = board.merge(sr, on="District_ID", how="left")
        if not live_weather_df.empty:
            board = board.merge(
                live_weather_df[["District_ID", "Temperature_C", "Humidity_Pct", "Heat_Index_C", "Trigger_Tier"]],
                on="District_ID", how="left",
            )
        board["Gross_Revenue_Cr"] = (board.get("Gross_Revenue_INR", 0).fillna(0) / 1e7).round(2)
        board = board.sort_values("Gross_Revenue_Cr", ascending=False).reset_index(drop=True)
        with head_r:
            st.download_button(
                "⬇ Export Summary CSV",
                data=df_to_csv_bytes(board),
                file_name="climatecool_control_tower_summary.csv",
                mime="text/csv",
                width="stretch",
            )
        show_cols = [
            c for c in [
                "District_Name", "State", "Region", "Network_Tier", "CII_Score", "CII_Category", "Modelled_TAM_Cr",
                "Gross_Revenue_Cr", "Units_Sold", "GM_Pct", "Temperature_C", "Humidity_Pct", "Heat_Index_C", "Trigger_Tier",
            ] if c in board.columns
        ]
        render_df(
            board[show_cols],
            height=360,
            column_config={
                "CII_Score": st.column_config.ProgressColumn("CII Score", min_value=0, max_value=100, format="%.1f"),
                "Modelled_TAM_Cr": st.column_config.NumberColumn("TAM (₹ Cr)", format="₹%.1f Cr"),
                "Gross_Revenue_Cr": st.column_config.NumberColumn("Revenue (₹ Cr)", format="₹%.2f Cr"),
                "GM_Pct": st.column_config.NumberColumn("GM %", format="%.1f%%"),
                "Temperature_C": st.column_config.NumberColumn("Temp", format="%.1f°C"),
                "Humidity_Pct": st.column_config.NumberColumn("RH", format="%.0f%%"),
                "Heat_Index_C": st.column_config.NumberColumn("Heat Index", format="%.1f°C"),
            },
        )

    render_provenance_badge(
        "Weather combines live Open-Meteo/OpenWeather feeds with climatology fallback (DP-01). "
        "Commercial monthly sales, inventory, and ad metrics are deterministic simulation (Seed 42, DP-21–DP-23). "
        "See Data Governance tab for full 23-row source audit."
    )
