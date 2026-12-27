"""In-memory SQLite Star-Schema SQL Analytics Warehouse for interactive executive querying."""

from __future__ import annotations

import re
import sqlite3
import time

import pandas as pd

CURATED_SQL_QUERIES: dict[str, str] = {
    "State Revenue, Margin & ROAS": """SELECT
  d.State,
  COUNT(DISTINCT d.District_ID) AS Districts,
  SUM(s.Units_Sold) AS Units_Sold,
  ROUND(SUM(s.Gross_Revenue_INR) / 1e7, 2) AS Gross_Rev_Cr,
  ROUND(SUM(s.Gross_Margin_INR) / SUM(s.Net_Revenue_INR) * 100.0, 1) AS GM_Pct,
  ROUND(SUM(m.Attributed_Revenue_INR) / NULLIF(SUM(m.Spend_INR), 0), 2) AS Blended_ROAS
FROM FACT_SALES s
JOIN DIM_DISTRICT d ON s.District_ID = d.District_ID
LEFT JOIN (
  SELECT District_ID, Date_Key, SUM(Spend_INR) AS Spend_INR, SUM(Attributed_Revenue_INR) AS Attributed_Revenue_INR
  FROM FACT_MARKETING
  GROUP BY District_ID, Date_Key
) m ON s.District_ID = m.District_ID AND s.Date_Key = m.Date_Key
GROUP BY d.State
ORDER BY Gross_Rev_Cr DESC;""",
    "Top 10 Peak-Summer Heatwave Districts": """SELECT
  d.District_Name,
  d.State,
  d.CII_Score,
  ROUND(AVG(w.Tmax_Observed), 1) AS Avg_May_Tmax_C,
  ROUND(AVG(w.Relative_Humidity), 1) AS Avg_May_RH_Pct,
  SUM(w.Heatwave_Days) AS Total_Heatwave_Days,
  ROUND(AVG(w.Heat_Score), 1) AS Avg_Heat_Score
FROM FACT_WEATHER w
JOIN DIM_DISTRICT d ON w.District_ID = d.District_ID
JOIN DIM_DATE dt ON w.Date_Key = dt.Date_Key
WHERE dt.Month_Num IN (4, 5, 6)
GROUP BY d.District_ID, d.District_Name, d.State, d.CII_Score
ORDER BY Total_Heatwave_Days DESC, Avg_Heat_Score DESC
LIMIT 10;""",
    "SKU Profitability & Mix vs Target": """WITH totals AS (
  SELECT SUM(Units_Sold) AS all_units, SUM(Gross_Margin_INR) AS all_gm FROM FACT_SALES
)
SELECT
  k.SKU_ID,
  k.SKU_Name,
  k.Category,
  SUM(s.Units_Sold) AS Units_Sold,
  ROUND(SUM(s.Units_Sold) * 100.0 / t.all_units, 1) AS Actual_Mix_Pct,
  k.Target_Volume_Mix_Pct AS Target_Mix_Pct,
  ROUND(SUM(s.Gross_Revenue_INR) / 1e7, 2) AS Gross_Rev_Cr,
  ROUND(SUM(s.Gross_Margin_INR) * 100.0 / t.all_gm, 1) AS Margin_Share_Pct
FROM FACT_SALES s
JOIN DIM_SKU k ON s.SKU_ID = k.SKU_ID
CROSS JOIN totals t
GROUP BY k.SKU_ID, k.SKU_Name, k.Category, k.Target_Volume_Mix_Pct, t.all_units, t.all_gm
ORDER BY Gross_Rev_Cr DESC;""",
    "Annual Revenue, Units & YoY Growth": """WITH yearly AS (
  SELECT
    dt.Year,
    SUM(s.Units_Sold) AS Units_Sold,
    SUM(s.Gross_Revenue_INR) AS Gross_Rev_INR,
    SUM(s.Gross_Margin_INR) AS GM_INR
  FROM FACT_SALES s
  JOIN DIM_DATE dt ON s.Date_Key = dt.Date_Key
  GROUP BY dt.Year
)
SELECT
  Year,
  Units_Sold,
  ROUND(Gross_Rev_INR / 1e7, 2) AS Gross_Rev_Cr,
  ROUND(GM_INR / 1e7, 2) AS Gross_Margin_Cr,
  ROUND((Gross_Rev_INR - LAG(Gross_Rev_INR) OVER (ORDER BY Year)) * 100.0
    / NULLIF(LAG(Gross_Rev_INR) OVER (ORDER BY Year), 0), 1) AS YoY_Rev_Growth_Pct
FROM yearly
ORDER BY Year;""",
    "Dealer Credit Capacity by District & Tier": """SELECT
  d.State,
  d.District_Name,
  COUNT(*) AS Total_Dealers,
  SUM(CASE WHEN dl.Dealer_Tier = 'Tier A' THEN 1 ELSE 0 END) AS Tier_A,
  SUM(CASE WHEN dl.Dealer_Tier = 'Tier B' THEN 1 ELSE 0 END) AS Tier_B,
  SUM(CASE WHEN dl.Dealer_Tier = 'Tier C' THEN 1 ELSE 0 END) AS Tier_C,
  ROUND(SUM(dl.Credit_Limit_INR) / 1e7, 2) AS Credit_Limit_Cr
FROM DIM_DEALER dl
JOIN DIM_DISTRICT d ON dl.District_ID = d.District_ID
GROUP BY d.State, d.District_Name
ORDER BY Credit_Limit_Cr DESC
LIMIT 12;""",
    "Marketing Efficiency by Heat Band": """SELECT
  CASE
    WHEN w.Heat_Score >= 70 THEN '1. Red (>=70)'
    WHEN w.Heat_Score >= 50 THEN '2. Amber (50-69)'
    WHEN w.Heat_Score >= 30 THEN '3. Pre-Peak (30-49)'
    ELSE '4. Baseline (<30)'
  END AS Heat_Band,
  COUNT(*) AS District_Months,
  ROUND(SUM(m.Spend_INR) / 1e5, 2) AS Spend_L,
  SUM(m.Conversions) AS Conversions,
  ROUND(SUM(m.Attributed_Revenue_INR) / NULLIF(SUM(m.Spend_INR), 0), 2) AS Blended_ROAS,
  ROUND(AVG(m.Conversion_Rate_Pct), 2) AS Avg_Conv_Rate_Pct
FROM FACT_MARKETING m
JOIN FACT_WEATHER w ON m.District_ID = w.District_ID AND m.Date_Key = w.Date_Key
GROUP BY Heat_Band
ORDER BY Heat_Band;""",
}

_FORBIDDEN_SQL = re.compile(
    r"\b(INSERT|UPDATE|DELETE|DROP|ALTER|CREATE|REPLACE|ATTACH|DETACH|PRAGMA|VACUUM|GRANT|REVOKE)\b",
    re.IGNORECASE,
)


class SQLWarehouse:
    """Loads star-schema DataFrames into SQLite for fast, safe read-only SQL analytics."""

    def __init__(self, app_data: dict[str, pd.DataFrame]):
        self.conn = sqlite3.connect(":memory:", check_same_thread=False)
        self.tables: list[str] = []
        for name, df in app_data.items():
            if df is None or df.empty:
                continue
            clean = df.copy()
            for col in clean.columns:
                if pd.api.types.is_datetime64_any_dtype(clean[col]):
                    clean[col] = clean[col].dt.strftime("%Y-%m-%d")
                elif str(clean[col].dtype) == "Int64":
                    clean[col] = clean[col].astype("float64")
            clean.to_sql(name, self.conn, if_exists="replace", index=False)
            self.tables.append(name)

    def execute_readonly(self, sql: str, max_rows: int = 500) -> tuple[pd.DataFrame, float, str | None]:
        """Validate and execute a read-only SELECT/WITH SQL statement."""
        query = (sql or "").strip().rstrip(";")
        if not query:
            return pd.DataFrame(), 0.0, "Please enter a SQL query."
        first_token = query.split(None, 1)[0].upper()
        if first_token not in ("SELECT", "WITH"):
            return pd.DataFrame(), 0.0, "Only read-only SELECT / WITH queries are permitted."
        if ";" in query:
            return pd.DataFrame(), 0.0, "Multiple SQL statements are not allowed."
        if _FORBIDDEN_SQL.search(query):
            return pd.DataFrame(), 0.0, "Write or DDL statements are blocked in read-only explorer mode."

        t0 = time.perf_counter()
        try:
            df = pd.read_sql_query(query, self.conn)
            ms = (time.perf_counter() - t0) * 1000.0
            if len(df) > max_rows:
                df = df.head(max_rows)
            return df, round(ms, 2), None
        except Exception as exc:
            ms = (time.perf_counter() - t0) * 1000.0
            return pd.DataFrame(), round(ms, 2), str(exc)

    def close(self) -> None:
        self.conn.close()
