"""SKU Portfolio Economics, Context-Aware Recommender, and 348-Dealer Network Analytics."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from config import PALETTE, TIER_COLORS
from src.dealer_engine import DealerEngine
from src.elasticity_engine import DEFAULT_PRICE_ELASTICITIES, ElasticityEngine
from src.sku_engine import SKUEngine
from utils.helpers import df_to_csv_bytes, format_currency, format_number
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
    sku_df = app_data.get("DIM_SKU", pd.DataFrame())
    sales_df = app_data.get("FACT_SALES", pd.DataFrame())
    dealer_df = app_data.get("DIM_DEALER", pd.DataFrame())
    dist_df = app_data.get("DIM_DISTRICT", pd.DataFrame())

    render_hero(
        "SKU Portfolio & Dealer Network",
        "Unit economics, volume-mix gap analysis, climate-aware SKU recommendation engine, and Tier A/B/C dealer credit capacity across all districts.",
        pills=[f"{len(sku_df)} Hero SKUs", f"{len(dealer_df)} Mapped Dealers"],
    )

    sku_eng = SKUEngine(sku_df, sales_df)
    card = sku_eng.build_sku_scorecard()
    dlr_eng = DealerEngine(dealer_df, dist_df)
    dlr_tiers = dlr_eng.get_dealer_tier_summary()
    dlr_cov = dlr_eng.get_district_coverage()

    tot_credit = float(dealer_df["Credit_Limit_INR"].sum()) if not dealer_df.empty else 0.0
    tier_a_cnt = int((dealer_df["Dealer_Tier"] == "Tier A").sum()) if not dealer_df.empty else 0
    best_gm_row = card.sort_values("Gross_Margin_Pct", ascending=False).iloc[0] if not card.empty else None

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Active Hero SKUs", str(len(card)), "30L to 135L portfolio", accent_color=PALETTE["primary"])
    with k2:
        render_kpi_card("Top Margin SKU", best_gm_row["SKU_ID"] if best_gm_row is not None else "—", f"{best_gm_row['Gross_Margin_Pct']:.1f}% GM" if best_gm_row is not None else "", delta_kind="positive", accent_color=PALETTE["emerald"])
    with k3:
        render_kpi_card("Mapped Dealers", format_number(len(dealer_df)), f"{tier_a_cnt} Tier A partners", accent_color=PALETTE["teal"])
    with k4:
        render_kpi_card("Total Credit Limit", format_currency(tot_credit), "Channel financing pool", accent_color=PALETTE["violet"])

    tab1, tab2, tab3, tab4 = st.tabs([
        "📦 SKU Unit Economics",
        "📈 Elasticity & Pricing",
        "🎯 Smart SKU Recommender",
        "🤝 Dealer Network",
    ])

    with tab1:
        if not card.empty:
            c1, c2 = st.columns(2, gap="medium")
            with c1:
                render_section_title("⚖️ Actual vs. Target Volume Mix (%)")
                fig_mix = go.Figure()
                short_names = card["SKU_Name"].str.replace("ClimateCool ", "", regex=False)
                fig_mix.add_trace(go.Bar(name="Target Mix %", x=short_names, y=card["Target_Volume_Mix_Pct"], marker_color="#CBD5E1"))
                fig_mix.add_trace(go.Bar(name="Actual Mix %", x=short_names, y=card["Actual_Volume_Mix_Pct"], marker_color=PALETTE["primary"]))
                fig_mix.update_layout(barmode="group")
                style_plotly_fig(fig_mix, height=340)
                render_chart(fig_mix, key="sku_mix_gap")
            with c2:
                render_section_title("⚡ Power vs. Air Throw vs. Gross Margin")
                fig_pos = px.scatter(
                    card, x="Air_Throw_Ft", y="Gross_Margin_Pct", size="Tank_Capacity_L",
                    color="SKU_ID", text="SKU_ID",
                    hover_data=["SKU_Name", "ASP_INR", "Power_Watts", "Unit_Margin_INR"],
                    color_discrete_sequence=[PALETTE["primary"], PALETTE["teal"], PALETTE["amber"], PALETTE["violet"]],
                    labels={"Air_Throw_Ft": "Air Throw (ft)", "Gross_Margin_Pct": "Gross Margin (%)"},
                )
                fig_pos.update_traces(textposition="top center")
                style_plotly_fig(fig_pos, height=340)
                render_chart(fig_pos, key="sku_pos_bubble")

            show = ["SKU_ID", "SKU_Name", "Category", "Tank_Capacity_L", "Air_Throw_Ft", "Power_Watts",
                    "ASP_INR", "Unit_Cost_INR", "Unit_Margin_INR", "Gross_Margin_Pct",
                    "Target_Volume_Mix_Pct", "Actual_Volume_Mix_Pct", "Mix_Gap_Pct", "Margin_Share_Pct"]
            render_df(
                card[[c for c in show if c in card.columns]],
                column_config={
                    "ASP_INR": st.column_config.NumberColumn("ASP", format="₹%,.0f"),
                    "Unit_Cost_INR": st.column_config.NumberColumn("Cost", format="₹%,.0f"),
                    "Unit_Margin_INR": st.column_config.NumberColumn("Unit Margin", format="₹%,.0f"),
                    "Gross_Margin_Pct": st.column_config.NumberColumn("GM %", format="%.1f%%"),
                    "Mix_Gap_Pct": st.column_config.NumberColumn("Mix Gap", format="%+.1f%%"),
                },
            )
        else:
            st.info("No SKU data available.")

    with tab2:
        render_section_title("📈 Empirical Heat Elasticity & Parametric Price Optimizer")
        el_eng = ElasticityEngine(sku_df, sales_df, app_data.get("FACT_WEATHER", pd.DataFrame()))
        heat_el_df = el_eng.estimate_heat_elasticity()
        if not heat_el_df.empty:
            st.caption(
                "**Heat Elasticity** is estimated empirically via log-linear OLS on historical sales × `Heat_Score` & humidity. "
                "Because historical `ASP_INR` is constant per SKU in this dataset (`nunique = 1`), the **Price Optimizer** uses "
                "transparent, adjustable consumer-durable own-price elasticity assumptions."
            )
            render_df(
                heat_el_df,
                height=185,
                column_config={
                    "Heat_Elasticity": st.column_config.NumberColumn("Heat Elast. (OLS)", format="%+.3f"),
                    "Humidity_Effect": st.column_config.NumberColumn("RH Effect", format="%+.3f"),
                    "Fit_R2": st.column_config.NumberColumn("R²", format="%.3f"),
                },
            )
        if not sku_df.empty:
            ec1, ec2, ec3 = st.columns(3)
            sku_pick = ec1.selectbox("Select SKU to Optimize", sku_df["SKU_ID"].tolist(), key="el_sku_sel")
            def_eps = DEFAULT_PRICE_ELASTICITIES.get(sku_pick, -1.2)
            eps_in = ec2.slider("Own-Price Elasticity (ε)", -2.5, -0.4, float(def_eps), 0.05, key="el_eps")
            disc_in = ec3.slider("Trade Discount (%)", 0.0, 12.0, 4.0, 0.5, key="el_disc")
            curve, psum = el_eng.simulate_price_curve(sku_pick, eps_in, discount_pct=disc_in)
            if not curve.empty:
                m1, m2, m3, m4 = st.columns(4)
                m1.metric("Current ASP", f"₹{psum['base_asp']:,.0f}")
                m2.metric("Profit-Optimal ASP", f"₹{psum['opt_asp']:,.0f}", delta=f"{psum['opt_change_pct']:+.1f}%")
                m3.metric("Optimal GM %", f"{psum['opt_gm_pct']:.1f}%")
                m4.metric("Est. Gross Profit Uplift", format_currency(psum["profit_uplift_inr"]))

                fig_el = go.Figure()
                fig_el.add_trace(go.Scatter(
                    x=curve["ASP_INR"], y=curve["Net_Revenue_INR"] / 1e7,
                    name="Net Revenue (₹ Cr)", mode="lines", line=dict(color=PALETTE["primary"], width=2.4),
                ))
                fig_el.add_trace(go.Scatter(
                    x=curve["ASP_INR"], y=curve["Gross_Profit_INR"] / 1e7,
                    name="Gross Profit (₹ Cr)", mode="lines", line=dict(color=PALETTE["emerald"], width=2.6),
                ))
                fig_el.add_vline(x=psum["base_asp"], line_dash="dot", line_color="#64748B", annotation_text="Current ASP")
                fig_el.add_vline(x=psum["opt_asp"], line_dash="dash", line_color=PALETTE["emerald"], annotation_text="Profit Optimal")
                fig_el.update_xaxes(title_text="ASP (₹)")
                fig_el.update_yaxes(title_text="₹ Cr")
                style_plotly_fig(fig_el, height=330, title=f"Price–Revenue–Profit Curve ({sku_pick}, ε = {eps_in:.2f})")
                render_chart(fig_el, key="sku_el_curve")

    with tab3:
        render_section_title("🎯 Context-Aware SKU Recommendation Engine")
        rc1, rc2, rc3, rc4 = st.columns(4)
        dist_opts = ["Custom Manual Input"] + (dist_df["District_Name"].tolist() if not dist_df.empty else [])
        pick_dist = rc1.selectbox("Load Climate From District", dist_opts, key="sku_rec_dist")
        def_temp, def_rh = 41.0, 30.0
        if pick_dist != "Custom Manual Input" and not live_weather_df.empty:
            lw = live_weather_df[live_weather_df["District_Name"] == pick_dist]
            if not lw.empty:
                def_temp = float(lw["Temperature_C"].iloc[0])
                def_rh = float(lw["Humidity_Pct"].iloc[0])
        temp_in = rc2.slider("Temperature (°C)", 20.0, 48.0, float(min(48.0, max(20.0, def_temp))), 0.5)
        rh_in = rc3.slider("Humidity (%)", 10.0, 95.0, float(min(95.0, max(10.0, def_rh))), 1.0)
        seg_in = rc4.selectbox("Customer Segment", ["Residential Mass", "Apartment / Compact", "Large Home / Independent", "Commercial / B2B"])
        room_sqft = st.slider("Room / Venue Area (sq ft)", 100, 1200, 300, 50)

        recs = sku_eng.recommend_skus(temp_in, rh_in, seg_in, room_sqft)
        if not recs.empty:
            top_rec = recs.iloc[0]
            st.success(
                f"🏆 **Recommended Hero SKU: {top_rec['SKU_Name']}** (Fit Score: **{top_rec['Fit_Score']:.1f}/100**) — "
                f"ASP ₹{top_rec['ASP_INR']:,.0f} · GM {top_rec['Gross_Margin_Pct']:.1f}% · *{top_rec['Rationale']}*"
            )
            render_df(
                recs[["SKU_ID", "SKU_Name", "Category", "Fit_Score", "Tank_Capacity_L", "Air_Throw_Ft", "Power_Watts", "ASP_INR", "Gross_Margin_Pct", "Rationale"]],
                column_config={
                    "Fit_Score": st.column_config.ProgressColumn("Fit Score", min_value=0, max_value=100, format="%.1f"),
                    "ASP_INR": st.column_config.NumberColumn("ASP", format="₹%,.0f"),
                },
            )

    with tab4:
        if dealer_df.empty:
            st.info("No dealer data available.")
        else:
            d1, d2 = st.columns([1.0, 1.4], gap="medium")
            with d1:
                render_section_title("Dealer Tier Distribution")
                fig_tier = px.pie(
                    dlr_tiers, values="Dealers", names="Dealer_Tier", hole=0.55,
                    color="Dealer_Tier", color_discrete_map=TIER_COLORS,
                )
                fig_tier.update_traces(textinfo="percent+value")
                style_plotly_fig(fig_tier, height=320)
                render_chart(fig_tier, key="dlr_tier_pie")
            with d2:
                render_section_title("Tier Mix by Top Districts")
                top_d = dlr_cov.head(12)
                fig_stk = px.bar(
                    top_d, x="District_Name", y=["Tier A", "Tier B", "Tier C"],
                    color_discrete_map=TIER_COLORS, barmode="stack",
                    labels={"value": "Dealers", "District_Name": ""},
                )
                style_plotly_fig(fig_stk, height=320)
                render_chart(fig_stk, key="dlr_dist_stack")

            # Searchable Dealer Directory
            render_section_title("🔎 Searchable Dealer Directory")
            f1, f2, f3 = st.columns([1.5, 1.0, 0.8])
            q = f1.text_input("Search Dealer Name or District", "", placeholder="e.g. Kota, Jaipur, Tier A...")
            tier_f = f2.multiselect("Filter Tier", ["Tier A", "Tier B", "Tier C"], default=["Tier A", "Tier B", "Tier C"])
            filtered_d = dealer_df[dealer_df["Dealer_Tier"].isin(tier_f)].copy()
            if q.strip():
                ql = q.strip().lower()
                filtered_d = filtered_d[
                    filtered_d["Dealer_Name"].str.lower().str.contains(ql, na=False)
                    | filtered_d["District_Name"].str.lower().str.contains(ql, na=False)
                ]
            with f3:
                st.write("")
                st.download_button(
                    "⬇ Export CSV",
                    data=df_to_csv_bytes(filtered_d),
                    file_name="climatecool_dealers_filtered.csv",
                    mime="text/csv",
                    width="stretch",
                )
            render_df(
                filtered_d,
                height=320,
                column_config={"Credit_Limit_INR": st.column_config.NumberColumn("Credit Limit", format="₹%,.0f")},
            )

    render_provenance_badge("SKU specifications align with ClimateCool product architecture; dealer records represent illustrative channel simulation (DP-22).")
