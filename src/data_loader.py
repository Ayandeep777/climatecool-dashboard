"""Star-schema Excel data loader, validator, enrichment utilities, and fallback data generator."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from config import resolve_excel_path

REQUIRED_CORE_SHEETS = [
    "DIM_DISTRICT",
    "DIM_SKU",
    "DIM_DATE",
    "FACT_SALES",
    "FACT_WEATHER",
]

ALL_EXPECTED_SHEETS = [
    "DATA_PROVENANCE",
    "DIM_DISTRICT",
    "DIM_SKU",
    "DIM_DATE",
    "DIM_DEALER",
    "FACT_WEATHER",
    "FACT_SALES",
    "FACT_INVENTORY",
    "FACT_MARKETING",
    "FACT_STAGE_GATE",
]


class DataLoader:
    """Loads, normalizes, and audits all sheets from the ClimateCool Excel star schema."""

    def __init__(self, source: str | Path | io.BytesIO | bytes | None = None):
        self.source = source
        self.data: dict[str, pd.DataFrame] = {}
        self.is_sample: bool = False
        self.source_label: str = "Synthetic Fallback"
        self.load_error: str | None = None

    def load_all(self) -> dict[str, pd.DataFrame]:
        """Load workbook from explicit source, project data dir, or fallback sample data."""
        try:
            excel_target: Any = None
            if isinstance(self.source, (bytes, bytearray)):
                excel_target = io.BytesIO(self.source)
                self.source_label = "Uploaded Excel Workbook"
            elif isinstance(self.source, io.BytesIO):
                excel_target = self.source
                self.source_label = "Uploaded Excel Workbook"
            elif self.source is not None:
                p = Path(self.source)
                if p.exists():
                    excel_target = p
                    self.source_label = p.name
            else:
                resolved = resolve_excel_path()
                if resolved is not None and resolved.exists():
                    excel_target = resolved
                    self.source_label = resolved.name

            if excel_target is None:
                self.is_sample = True
                self.data = self._create_sample_data()
                return self.data

            raw = pd.read_excel(excel_target, sheet_name=None, engine="openpyxl")
            cleaned: dict[str, pd.DataFrame] = {}
            for sheet_name, df in raw.items():
                key = str(sheet_name).strip().replace(" ", "_").replace(".", "_")
                frame = df.copy()
                frame.columns = [str(c).strip() for c in frame.columns]
                cleaned[key] = frame

            self.data = self._normalize_types(cleaned)
            self.is_sample = False
            return self.data
        except Exception as exc:  # pragma: no cover - defensive fallback
            self.load_error = str(exc)
            self.is_sample = True
            self.source_label = "Synthetic Fallback (Load Error)"
            self.data = self._create_sample_data()
            return self.data

    def _normalize_types(self, data: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
        """Ensure date keys, dates, and numeric fields have consistent dtypes."""
        if "DIM_DATE" in data and not data["DIM_DATE"].empty:
            dd = data["DIM_DATE"]
            if "Date_Key" in dd.columns:
                dd["Date_Key"] = pd.to_numeric(dd["Date_Key"], errors="coerce").astype("Int64")
            if "Date" in dd.columns:
                dd["Date"] = pd.to_datetime(dd["Date"], errors="coerce")
            for col in ("Year", "Month_Num"):
                if col in dd.columns:
                    dd[col] = pd.to_numeric(dd[col], errors="coerce").astype("Int64")

        for fact_name in ("FACT_WEATHER", "FACT_SALES", "FACT_INVENTORY", "FACT_MARKETING"):
            if fact_name in data and not data[fact_name].empty:
                df = data[fact_name]
                if "Date_Key" in df.columns:
                    df["Date_Key"] = pd.to_numeric(df["Date_Key"], errors="coerce").astype("Int64")
                    df["Date"] = pd.to_datetime(
                        df["Date_Key"].astype(str), format="%Y%m%d", errors="coerce"
                    )

        if "DIM_DISTRICT" in data and not data["DIM_DISTRICT"].empty:
            dist = data["DIM_DISTRICT"]
            num_cols = [
                "Pop_M", "Urban_Pct", "Base_Tmax_May", "Base_RH_May", "Dist_Readiness",
                "AC_Gap", "Latitude", "Longitude", "Heat_Intensity_Score",
                "Humidity_Suitability_Score", "Urban_Pop_M", "Urban_Households_Score",
                "Category_Demand_Score", "CII_Score", "CII_Rank", "TAM_Share_Pct",
                "Modelled_TAM_Cr",
            ]
            for col in num_cols:
                if col in dist.columns:
                    dist[col] = pd.to_numeric(dist[col], errors="coerce")

        return data

    def get_sheet(self, sheet_name: str) -> pd.DataFrame:
        key = sheet_name.strip().replace(" ", "_").replace(".", "_")
        return self.data.get(key, pd.DataFrame())

    @staticmethod
    def _create_sample_data() -> dict[str, pd.DataFrame]:
        """Create compact, internally consistent fallback dataset for demo/error recovery."""
        rng = np.random.default_rng(42)
        districts = pd.DataFrame(
            [
                ("DIST_001", "Kota", "Rajasthan", 1.95, 60.3, 42.5, 26.0, 72, 62, 25.18, 75.83, 90, 85, 1.18, 15, 77.8, 67.57, 1, "High", 4.47, 98.31),
                ("DIST_002", "Bikaner", "Rajasthan", 2.36, 33.9, 42.1, 24.0, 68, 71, 28.01, 73.31, 82, 90, 0.80, 15, 79.2, 67.28, 2, "High", 4.89, 107.69),
                ("DIST_003", "Delhi", "Delhi/NCR", 16.79, 97.5, 40.2, 38.0, 92, 45, 28.61, 77.21, 44, 55, 16.37, 100, 46.6, 62.69, 3, "Medium", 12.17, 267.63),
                ("DIST_004", "Agra", "Uttar Pradesh", 4.42, 45.8, 41.8, 32.0, 80, 72, 27.18, 78.01, 76, 70, 2.02, 15, 73.2, 62.18, 4, "Medium", 6.19, 136.20),
                ("DIST_005", "Jaipur", "Rajasthan", 6.63, 52.4, 40.9, 30.0, 84, 58, 26.91, 75.79, 64, 72, 3.47, 28, 65.0, 57.29, 5, "Medium", 6.99, 153.69),
            ],
            columns=[
                "District_ID", "District_Name", "State", "Pop_M", "Urban_Pct", "Base_Tmax_May",
                "Base_RH_May", "Dist_Readiness", "AC_Gap", "Latitude", "Longitude",
                "Heat_Intensity_Score", "Humidity_Suitability_Score", "Urban_Pop_M",
                "Urban_Households_Score", "Category_Demand_Score", "CII_Score", "CII_Rank",
                "CII_Category", "TAM_Share_Pct", "Modelled_TAM_Cr",
            ],
        )
        skus = pd.DataFrame(
            [
                ("SKU_001", "ClimateCool Personal Tower 30L", "Personal / Economy", 30, 25, 130, 6500, 20, 4800, 26.15),
                ("SKU_002", "ClimateCool Mass Desert 65L", "Mass / Desert", 65, 45, 190, 9800, 45, 6900, 29.59),
                ("SKU_003", "ClimateCool Heavy Desert 90L", "Large-room / Desert", 90, 60, 230, 13500, 25, 9200, 31.85),
                ("SKU_004", "ClimateCool Institutional 135L", "Institutional / B2B", 135, 80, 320, 18500, 10, 12400, 32.97),
            ],
            columns=[
                "SKU_ID", "SKU_Name", "Category", "Tank_Capacity_L", "Air_Throw_Ft",
                "Power_Watts", "ASP_INR", "Target_Volume_Mix_Pct", "Unit_Cost_INR", "Gross_Margin_Pct",
            ],
        )
        dates = pd.date_range("2024-01-01", "2026-12-01", freq="MS")
        season_weights = {1: 0.01, 2: 0.025, 3: 0.12, 4: 0.28, 5: 0.34, 6: 0.15, 7: 0.03, 8: 0.015, 9: 0.01, 10: 0.008, 11: 0.006, 12: 0.006}
        season_phases = {1: "Pre-Season Ramp", 2: "Pre-Season Ramp", 3: "Peak Summer", 4: "Peak Summer", 5: "Peak Summer", 6: "Peak Summer", 7: "Monsoon Taper", 8: "Monsoon Taper", 9: "Monsoon Taper", 10: "Off-Season / Winter", 11: "Off-Season / Winter", 12: "Off-Season / Winter"}
        dim_date = pd.DataFrame([
            {
                "Date_Key": int(d.strftime("%Y%m%d")),
                "Date": d,
                "Year": d.year,
                "Month_Num": d.month,
                "Month_Name": d.strftime("%B"),
                "Quarter": f"Q{(d.month - 1) // 3 + 1}",
                "Season_Phase": season_phases[d.month],
                "Season_Weight": season_weights[d.month],
            }
            for d in dates
        ])

        sales_rows, weather_rows, inv_rows, mkt_rows = [], [], [], []
        for _, dd in dim_date.iterrows():
            m = int(dd["Month_Num"])
            dk = int(dd["Date_Key"])
            sw = float(dd["Season_Weight"])
            for _, dist in districts.iterrows():
                did = dist["District_ID"]
                normal = dist["Base_Tmax_May"] - 14 * np.cos((m - 5) * np.pi / 6) ** 2
                anom = float(rng.normal(0.5, 1.2))
                tmax = round(float(normal + anom), 1)
                rh = round(float(np.clip(dist["Base_RH_May"] + (25 if m in (7, 8, 9) else 0) + rng.normal(0, 5), 15, 92)), 1)
                hw = int(max(0, round((tmax - 39.5) * 2.1))) if m in (4, 5, 6) else 0
                hs = round(float(np.clip((tmax - 28) * 3.8 + hw * 3.5 - max(0, rh - 55) * 0.4, 0, 100)), 1)
                weather_rows.append({
                    "Weather_ID": f"WTH_{did}_{dk}", "Date_Key": dk, "Date": dd["Date"], "District_ID": did,
                    "Tmax_Observed": tmax, "Tmin_Observed": round(tmax - 12.0, 1), "Normal_Tmax": round(normal, 1),
                    "Temp_Anomaly": round(anom, 2), "Relative_Humidity": rh, "Rainfall_mm": round(float(max(0, rng.normal(12 + (80 if m in (7, 8) else 0), 8))), 1),
                    "Heatwave_Days": hw, "Heat_Score": hs,
                })
                d_units_total = 0
                for _, sku in skus.iterrows():
                    units = int(max(1, round(sw * (dist["CII_Score"] / 40) * (sku["Target_Volume_Mix_Pct"] * 1.4) * rng.uniform(0.8, 1.25))))
                    asp = float(sku["ASP_INR"])
                    cost = float(sku["Unit_Cost_INR"])
                    gross = units * asp
                    net = round(gross * 0.96, 2)
                    cogs = units * cost
                    d_units_total += units
                    sales_rows.append({
                        "Sales_ID": f"SLS_{len(sales_rows)+1:06d}", "Date_Key": dk, "Date": dd["Date"],
                        "District_ID": did, "SKU_ID": sku["SKU_ID"], "Units_Sold": units, "ASP_INR": asp,
                        "Gross_Revenue_INR": gross, "Net_Revenue_INR": net, "COGS_INR": cogs,
                        "Gross_Margin_INR": round(net - cogs, 2),
                    })
                    inv_rows.append({
                        "Inv_ID": f"INV_{did}_{sku['SKU_ID']}_{dk}", "Date_Key": dk, "Date": dd["Date"],
                        "District_ID": did, "SKU_ID": sku["SKU_ID"], "Opening_Stock": 25,
                        "Inbound_Shipments": max(0, units - 2), "Transfers_In": 0, "Transfers_Out": 0,
                        "Units_Sold": units, "Closing_Stock": max(5, 25 + max(0, units - 2) - units),
                        "Stockout_Days": 0 if units < 25 else 2, "Days_Of_Cover": round(max(10.0, 25 / max(1, units) * 30), 1),
                    })
                spend = round(d_units_total * 420 * rng.uniform(0.85, 1.2), 2)
                clicks = max(50, int(spend / 18))
                conv = max(1, int(d_units_total * 0.72))
                mkt_rows.append({
                    "Mktg_ID": f"MKT_{did}_{dk}", "Date_Key": dk, "Date": dd["Date"], "District_ID": did,
                    "Spend_INR": spend, "Impressions": clicks * 24, "Clicks": clicks, "CTR_Pct": 4.17,
                    "Conversions": conv, "Conversion_Rate_Pct": round(conv / clicks * 100, 2),
                    "Attributed_Revenue_INR": conv * 10500.0, "ROAS": round((conv * 10500.0) / max(1.0, spend), 2),
                })

        dealer_rows = []
        for idx, (_, dist) in enumerate(districts.iterrows()):
            for j in range(1, 13):
                tier = ["Tier A", "Tier B", "Tier C"][(idx + j) % 3]
                credit = {"Tier A": 2500000, "Tier B": 1200000, "Tier C": 500000}[tier]
                dealer_rows.append({
                    "Dealer_ID": f"DLR_{len(dealer_rows)+1:04d}",
                    "Dealer_Name": f"{dist['District_Name']} Appliances {j}",
                    "District_ID": dist["District_ID"], "District_Name": dist["District_Name"],
                    "Dealer_Tier": tier, "Credit_Limit_INR": credit, "Active_Status": "Active",
                })

        return {
            "DIM_DISTRICT": districts,
            "DIM_SKU": skus,
            "DIM_DATE": dim_date,
            "DIM_DEALER": pd.DataFrame(dealer_rows),
            "FACT_WEATHER": pd.DataFrame(weather_rows),
            "FACT_SALES": pd.DataFrame(sales_rows),
            "FACT_INVENTORY": pd.DataFrame(inv_rows),
            "FACT_MARKETING": pd.DataFrame(mkt_rows),
            "FACT_STAGE_GATE": pd.DataFrame([
                ("GATE_001", 1, "Data & Model Readiness", "Aug-Oct 2026", "MAPE <= 15%", "MAPE <= 15.0%", "MAPE = 11.6%", "PASS", "PROCEED TO COMMERCIALIZATION"),
                ("GATE_002", 2, "Commercial Readiness", "Oct 2026-Jan 2027", "Dealer Tiering", ">= 300 Dealers", "348 Dealers Mapped", "PASS", "PROCEED TO PRE-SEASON"),
            ], columns=["Gate_Audit_ID", "Gate_Number", "Gate_Name", "Evaluation_Period", "KPI_Name", "Hurdle_Threshold", "Actual_Value", "Pass_Fail_Status", "Decision_Recommendation"]),
            "DATA_PROVENANCE": pd.DataFrame([
                ("DP-00", "Fallback Demo Dataset", "Illustrative Synthetic Data", "Built-in ClimateCool Generator", "", "2026", "ILLUSTRATIVE", "Upload Excel workbook"),
            ], columns=["Data_ID", "Metric_Name", "Value_Classification", "Source_Entity", "Source_URL", "Source_Date", "Confidence_Score", "Replacement_Roadmap"]),
        }


def audit_dataset(app_data: dict[str, pd.DataFrame]) -> pd.DataFrame:
    """Compute data health diagnostics across all loaded star-schema tables."""
    pk_map = {
        "DATA_PROVENANCE": "Data_ID",
        "DIM_DISTRICT": "District_ID",
        "DIM_SKU": "SKU_ID",
        "DIM_DATE": "Date_Key",
        "DIM_DEALER": "Dealer_ID",
        "FACT_WEATHER": "Weather_ID",
        "FACT_SALES": "Sales_ID",
        "FACT_INVENTORY": "Inv_ID",
        "FACT_MARKETING": "Mktg_ID",
        "FACT_STAGE_GATE": "Gate_Audit_ID",
    }
    rows = []
    for sheet in ALL_EXPECTED_SHEETS:
        df = app_data.get(sheet, pd.DataFrame())
        if df.empty:
            rows.append({
                "Table": sheet,
                "Status": "Missing",
                "Rows": 0,
                "Columns": 0,
                "Null Cells": 0,
                "Duplicate PKs": 0,
                "Coverage": "—",
            })
            continue
        pk = pk_map.get(sheet)
        dup_pk = int(df[pk].duplicated().sum()) if pk and pk in df.columns else 0
        coverage = "—"
        if "Date" in df.columns and df["Date"].notna().any():
            dmin = pd.to_datetime(df["Date"]).min().strftime("%Y-%m")
            dmax = pd.to_datetime(df["Date"]).max().strftime("%Y-%m")
            coverage = f"{dmin} → {dmax}"
        rows.append({
            "Table": sheet,
            "Status": "Healthy" if dup_pk == 0 else "Check Duplicates",
            "Rows": len(df),
            "Columns": len(df.columns),
            "Null Cells": int(df.isna().sum().sum()),
            "Duplicate PKs": dup_pk,
            "Coverage": coverage,
        })
    return pd.DataFrame(rows)


def filter_fact_tables(
    app_data: dict[str, pd.DataFrame],
    years: list[int] | None = None,
    states: list[str] | None = None,
    phases: list[str] | None = None,
    skus: list[str] | None = None,
) -> dict[str, pd.DataFrame]:
    """Return a filtered view of dimension and fact tables respecting global sidebar filters."""
    dist = app_data.get("DIM_DISTRICT", pd.DataFrame()).copy()
    dim_date = app_data.get("DIM_DATE", pd.DataFrame()).copy()
    dim_sku = app_data.get("DIM_SKU", pd.DataFrame()).copy()

    if states and "State" in dist.columns:
        dist = dist[dist["State"].isin(states)].copy()
    valid_dids = set(dist["District_ID"].dropna().unique()) if "District_ID" in dist.columns else set()

    if years and "Year" in dim_date.columns:
        dim_date = dim_date[dim_date["Year"].isin(years)].copy()
    if phases and "Season_Phase" in dim_date.columns:
        dim_date = dim_date[dim_date["Season_Phase"].isin(phases)].copy()
    valid_dks = set(dim_date["Date_Key"].dropna().unique()) if "Date_Key" in dim_date.columns else set()

    if skus and "SKU_ID" in dim_sku.columns:
        dim_sku = dim_sku[dim_sku["SKU_ID"].isin(skus)].copy()
    valid_skus = set(dim_sku["SKU_ID"].dropna().unique()) if "SKU_ID" in dim_sku.columns else set()

    out = dict(app_data)
    out["DIM_DISTRICT"] = dist
    out["DIM_DATE"] = dim_date
    out["DIM_SKU"] = dim_sku

    if "DIM_DEALER" in app_data and not app_data["DIM_DEALER"].empty:
        dlr = app_data["DIM_DEALER"]
        if valid_dids and "District_ID" in dlr.columns:
            dlr = dlr[dlr["District_ID"].isin(valid_dids)]
        out["DIM_DEALER"] = dlr.copy()

    for key in ("FACT_SALES", "FACT_INVENTORY", "FACT_WEATHER", "FACT_MARKETING"):
        df = app_data.get(key, pd.DataFrame())
        if df.empty:
            out[key] = df.copy()
            continue
        f = df.copy()
        if valid_dids and "District_ID" in f.columns:
            f = f[f["District_ID"].isin(valid_dids)]
        if valid_dks and "Date_Key" in f.columns:
            f = f[f["Date_Key"].isin(valid_dks)]
        if key in ("FACT_SALES", "FACT_INVENTORY") and valid_skus and "SKU_ID" in f.columns:
            f = f[f["SKU_ID"].isin(valid_skus)]
        out[key] = f

    return out
