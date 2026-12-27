"""Data Governance, 23-row Provenance Audit Ledger, Schema Health Checks, and Excel Upload."""

from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from config import PALETTE
from src.data_loader import audit_dataset
from src.warehouse import CURATED_SQL_QUERIES, SQLWarehouse
from utils.helpers import df_to_csv_bytes
from utils.ui import (
    render_chart,
    render_df,
    render_hero,
    render_kpi_card,
    render_section_title,
    style_plotly_fig,
)


def render(raw_data: dict[str, pd.DataFrame], source_label: str, is_sample: bool) -> None:
    prov_df = raw_data.get("DATA_PROVENANCE", pd.DataFrame())
    health_df = audit_dataset(raw_data)

    render_hero(
        "Data Governance & Provenance",
        "Complete lineage transparency separating verified external data, NSE filings, modelled proxies, business assumptions, and illustrative simulations.",
        pills=[f"Workbook: {source_label}", "Audit-Ready Star Schema"],
    )

    healthy_cnt = int((health_df["Status"] == "Healthy").sum())
    total_rows = int(health_df["Rows"].sum())
    total_nulls = int(health_df["Null Cells"].sum())

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_kpi_card("Healthy Tables", f"{healthy_cnt}/{len(health_df)}", "Star-schema checks", delta_kind="positive" if healthy_cnt == len(health_df) else "neutral", accent_color=PALETTE["emerald"])
    with k2:
        render_kpi_card("Total Records", f"{total_rows:,}", "Across all sheets", accent_color=PALETTE["primary"])
    with k3:
        render_kpi_card("Null Cells", f"{total_nulls:,}", "Data completeness", delta_kind="positive" if total_nulls == 0 else "neutral", accent_color=PALETTE["teal"])
    with k4:
        render_kpi_card("Source Mode", "Sample" if is_sample else "Workbook", "Live upload supported", accent_color=PALETTE["amber"] if is_sample else PALETTE["violet"])

    st.write("")
    tab_gov, tab_sql = st.tabs(["🛡️ Governance & Health", "🧮 Live SQL Explorer (Star Schema)"])

    with tab_sql:
        render_section_title("🧮 Interactive Read-Only SQL Explorer (SQLite Star Schema)")
        st.caption(
            "Query all 10 normalized star-schema tables live in-memory (`DIM_DISTRICT`, `DIM_SKU`, `DIM_DATE`, "
            "`DIM_DEALER`, `FACT_SALES`, `FACT_WEATHER`, `FACT_INVENTORY`, `FACT_MARKETING`, `FACT_STAGE_GATE`, `DATA_PROVENANCE`). "
            "Read-only `SELECT` / `WITH` statements only."
        )
        tpl_name = st.selectbox("Load Curated Executive Query", list(CURATED_SQL_QUERIES.keys()), key="sql_tpl")
        if st.session_state.get("sql_last_tpl") != tpl_name:
            st.session_state["sql_editor"] = CURATED_SQL_QUERIES[tpl_name]
            st.session_state["sql_last_tpl"] = tpl_name
        sql_text = st.text_area("SQL Query", height=210, key="sql_editor")
        b_run, _ = st.columns([1, 4])
        if b_run.button("▶ Run SQL Query", type="primary", width="stretch"):
            pass
        # Always execute active query so switching templates shows instant results
        wh = SQLWarehouse(raw_data)
        try:
            res_df, exec_ms, err = wh.execute_readonly(sql_text)
        finally:
            wh.close()
        if err:
            st.error(f"SQL Error: {err}")
        else:
            sc1, sc2 = st.columns([3, 1])
            sc1.caption(f"Returned **{len(res_df):,} rows** in **{exec_ms:.1f} ms** · Tables: `{len(raw_data)}`")
            with sc2:
                st.download_button(
                    "⬇ Export Query CSV",
                    data=df_to_csv_bytes(res_df),
                    file_name="climatecool_sql_result.csv",
                    mime="text/csv",
                    width="stretch",
                )
            render_df(res_df, height=340)

    with tab_gov:
        c1, c2 = st.columns([1.25, 1.0], gap="medium")
        with c1:
            render_section_title("🏥 Star-Schema Health Diagnostics")
            render_df(health_df, height=340)
        with c2:
            render_section_title("📊 Provenance Breakdown by Classification")
            if not prov_df.empty and "Value_Classification" in prov_df.columns:
                vc = prov_df["Value_Classification"].value_counts().reset_index()
                vc.columns = ["Classification", "Metrics"]
                fig_vc = px.bar(
                    vc, x="Metrics", y="Classification", orientation="h",
                    color="Classification",
                    color_discrete_sequence=[PALETTE["emerald"], PALETTE["primary"], PALETTE["amber"], PALETTE["teal"], PALETTE["violet"], "#94A3B8"],
                )
                style_plotly_fig(fig_vc, height=340)
                fig_vc.update_layout(showlegend=False)
                render_chart(fig_vc, key="ds_prov_bar")
            else:
                st.info("No provenance metadata found.")

        # Full filterable Provenance Audit Ledger
        hl, hr = st.columns([3, 1])
        with hl:
            render_section_title("📜 Verified Data Provenance Ledger (DP-01 to DP-23)")
        if not prov_df.empty:
            f1, f2 = st.columns(2)
            cls_opts = sorted(prov_df["Value_Classification"].dropna().unique()) if "Value_Classification" in prov_df.columns else []
            conf_opts = sorted(prov_df["Confidence_Score"].dropna().unique()) if "Confidence_Score" in prov_df.columns else []
            sel_cls = f1.multiselect("Filter Classification", cls_opts, default=cls_opts)
            sel_conf = f2.multiselect("Filter Confidence", conf_opts, default=conf_opts)
            pf = prov_df.copy()
            if sel_cls:
                pf = pf[pf["Value_Classification"].isin(sel_cls)]
            if sel_conf:
                pf = pf[pf["Confidence_Score"].isin(sel_conf)]
            with hr:
                st.download_button(
                    "⬇ Export Audit CSV",
                    data=df_to_csv_bytes(pf),
                    file_name="climatecool_data_provenance.csv",
                    mime="text/csv",
                    width="stretch",
                )
            render_df(
                pf,
                height=420,
                column_config={"Source_URL": st.column_config.LinkColumn("Source Link", display_text="Open Source ↗")},
            )

    with st.expander("🏗️ Star-Schema Architecture Reference"):
        st.markdown(
            """
            ```text
                       ┌──────────────────┐
                       │    DIM_DATE      │ (60 months: 2022–2026)
                       └────────┬─────────┘
                                │ Date_Key
            ┌───────────────────┼───────────────────┐
            ▼                   ▼                   ▼
     ┌─────────────┐     ┌─────────────┐     ┌───────────────┐
     │ FACT_WEATHER│     │ FACT_SALES  │     │FACT_MARKETING │
     │ (1,320 rows)│     │ (4,650 rows)│     │ (1,320 rows)  │
     └──────┬──────┘     └──┬───────┬──┘     └───────┬───────┘
            │               │       │                │
            │ District_ID   │       │ SKU_ID         │ District_ID
            ▼               ▼       ▼                ▼
     ┌─────────────────────────┐  ┌────────────────────┐
     │      DIM_DISTRICT       │  │      DIM_SKU       │
     │ (22 districts + lat/lon)│  │ (4 hero cooler SKUs│
     └────────────┬────────────┘  └─────────┬──────────┘
                  │                         │
                  ▼                         ▼
          ┌──────────────┐          ┌────────────────┐
          │  DIM_DEALER  │          │ FACT_INVENTORY │
          │ (348 dealers)│          │  (5,280 rows)  │
          └──────────────┘          └────────────────┘
            ```
            **Governance Tables:** `DATA_PROVENANCE` (23 source records) · `FACT_STAGE_GATE` (5 release gates)
            """
        )
