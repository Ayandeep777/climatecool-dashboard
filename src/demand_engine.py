"""Scikit-learn demand forecasting engine with out-of-sample holdout & scenario simulation."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor, RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

FEATURE_COLS = [
    "Month_Sin",
    "Month_Cos",
    "Season_Weight",
    "Heat_Score",
    "Temp_Anomaly",
    "Relative_Humidity",
    "CII_Score",
    "Spend_INR_K",
    "Lag_1_Units",
    "Lag_12_Units",
]


@dataclass
class ModelBenchmark:
    name: str
    wmape: float
    mape: float
    mae: float
    rmse: float
    r2: float
    predictions: np.ndarray
    feature_importance: pd.DataFrame


def _safe_wmape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    denom = float(np.sum(np.abs(y_true)))
    if denom < 1e-9:
        return 0.0
    return float(np.sum(np.abs(y_true - y_pred)) / denom * 100.0)


def _safe_mape(y_true: np.ndarray, y_pred: np.ndarray) -> float:
    # Exclude near-zero winter months (< 5 units) so tiny denominators don't distort MAPE
    mask = np.abs(y_true) >= 5.0
    if not mask.any():
        mask = np.abs(y_true) >= 1.0
    if not mask.any():
        return 0.0
    return float(np.mean(np.abs((y_true[mask] - y_pred[mask]) / y_true[mask])) * 100.0)


class DemandEngine:
    """Builds district-month ML panel, benchmarks 3 regressors, and runs 12-month scenario forecasts."""

    def __init__(
        self,
        sales_df: pd.DataFrame,
        weather_df: pd.DataFrame,
        district_df: pd.DataFrame,
        date_df: pd.DataFrame,
        marketing_df: pd.DataFrame | None = None,
    ):
        self.sales_df = sales_df.copy() if sales_df is not None else pd.DataFrame()
        self.weather_df = weather_df.copy() if weather_df is not None else pd.DataFrame()
        self.district_df = district_df.copy() if district_df is not None else pd.DataFrame()
        self.date_df = date_df.copy() if date_df is not None else pd.DataFrame()
        self.marketing_df = marketing_df.copy() if marketing_df is not None else pd.DataFrame()

    def build_panel(self) -> pd.DataFrame:
        """Aggregate sales, weather, date seasonality, district CII, and ad spend to District-Month."""
        if self.sales_df.empty or self.district_df.empty:
            return pd.DataFrame()

        sales_m = (
            self.sales_df.groupby(["Date_Key", "District_ID"], as_index=False)
            .agg(Units_Sold=("Units_Sold", "sum"), Gross_Revenue_INR=("Gross_Revenue_INR", "sum"))
        )
        panel = sales_m.copy()

        if not self.weather_df.empty:
            w_cols = ["Date_Key", "District_ID", "Heat_Score", "Temp_Anomaly", "Relative_Humidity", "Tmax_Observed"]
            avail = [c for c in w_cols if c in self.weather_df.columns]
            panel = panel.merge(self.weather_df[avail], on=["Date_Key", "District_ID"], how="left")

        if not self.date_df.empty:
            d_cols = ["Date_Key", "Date", "Year", "Month_Num", "Month_Name", "Season_Phase", "Season_Weight"]
            avail = [c for c in d_cols if c in self.date_df.columns]
            panel = panel.merge(self.date_df[avail], on="Date_Key", how="left")
        else:
            panel["Date"] = pd.to_datetime(panel["Date_Key"].astype(str), format="%Y%m%d", errors="coerce")
            panel["Year"] = panel["Date"].dt.year
            panel["Month_Num"] = panel["Date"].dt.month
            panel["Season_Weight"] = 0.08

        dist_cols = ["District_ID", "District_Name", "State", "CII_Score", "Pop_M"]
        avail = [c for c in dist_cols if c in self.district_df.columns]
        panel = panel.merge(self.district_df[avail], on="District_ID", how="left")

        if not self.marketing_df.empty and "Spend_INR" in self.marketing_df.columns:
            mkt = self.marketing_df.groupby(["Date_Key", "District_ID"], as_index=False)["Spend_INR"].sum()
            mkt["Spend_INR_K"] = mkt["Spend_INR"] / 1000.0
            panel = panel.merge(mkt[["Date_Key", "District_ID", "Spend_INR_K"]], on=["Date_Key", "District_ID"], how="left")
        else:
            panel["Spend_INR_K"] = 0.0

        panel["Date"] = pd.to_datetime(panel["Date"], errors="coerce")
        panel = panel.sort_values(["District_ID", "Date"]).reset_index(drop=True)
        panel["Month_Sin"] = np.sin(2.0 * np.pi * panel["Month_Num"].astype(float) / 12.0)
        panel["Month_Cos"] = np.cos(2.0 * np.pi * panel["Month_Num"].astype(float) / 12.0)
        panel["Lag_1_Units"] = panel.groupby("District_ID")["Units_Sold"].shift(1)
        panel["Lag_12_Units"] = panel.groupby("District_ID")["Units_Sold"].shift(12)

        for col in FEATURE_COLS:
            if col not in panel.columns:
                panel[col] = 0.0
            panel[col] = pd.to_numeric(panel[col], errors="coerce")

        # Fill initial lags cleanly using district-month median or global median
        panel["Lag_1_Units"] = panel["Lag_1_Units"].fillna(panel["Units_Sold"].median())
        panel["Lag_12_Units"] = panel["Lag_12_Units"].fillna(panel["Units_Sold"].median())
        for col in ("Heat_Score", "Temp_Anomaly", "Relative_Humidity", "CII_Score", "Spend_INR_K", "Season_Weight"):
            med = panel[col].median() if panel[col].notna().any() else 0.0
            panel[col] = panel[col].fillna(med)

        return panel

    def train_and_benchmark(self, panel: pd.DataFrame) -> dict[str, Any]:
        """Train Ridge, Random Forest, and Gradient Boosting with temporal holdout validation."""
        if panel.empty or len(panel) < 30:
            return {"error": "Insufficient rows to train ML forecasting models (need >= 30 district-months)."}

        years = sorted(panel["Year"].dropna().unique())
        test_year = int(years[-1]) if len(years) >= 2 else None
        if test_year is not None:
            train_df = panel[panel["Year"] < test_year].copy()
            test_df = panel[panel["Year"] == test_year].copy()
        else:
            split = int(len(panel) * 0.75)
            train_df = panel.iloc[:split].copy()
            test_df = panel.iloc[split:].copy()

        if train_df.empty or test_df.empty:
            return {"error": "Unable to create valid temporal train/test split."}

        X_train, y_train = train_df[FEATURE_COLS].values, train_df["Units_Sold"].values.astype(float)
        X_test, y_test = test_df[FEATURE_COLS].values, test_df["Units_Sold"].values.astype(float)

        models = {
            "Gradient Boosting": GradientBoostingRegressor(
                n_estimators=180, max_depth=3, learning_rate=0.06, random_state=42
            ),
            "Random Forest": RandomForestRegressor(
                n_estimators=180, max_depth=10, min_samples_leaf=2, random_state=42, n_jobs=-1
            ),
            "Ridge Regression": Pipeline([
                ("scaler", StandardScaler()),
                ("ridge", Ridge(alpha=2.0)),
            ]),
        }

        benchmarks: list[ModelBenchmark] = []
        fitted_models: dict[str, Any] = {}

        for name, estimator in models.items():
            estimator.fit(X_train, y_train)
            preds = np.clip(estimator.predict(X_test), 0.0, None)
            wmape = _safe_wmape(y_test, preds)
            mape = _safe_mape(y_test, preds)
            mae = float(mean_absolute_error(y_test, preds))
            rmse = float(np.sqrt(mean_squared_error(y_test, preds)))
            r2 = float(r2_score(y_test, preds)) if len(y_test) > 1 else 0.0

            if hasattr(estimator, "feature_importances_"):
                imps = estimator.feature_importances_
            else:
                coefs = np.abs(estimator.named_steps["ridge"].coef_)
                imps = coefs / max(1e-9, coefs.sum())

            fi_df = (
                pd.DataFrame({"Feature": FEATURE_COLS, "Importance": imps})
                .sort_values("Importance", ascending=False)
                .reset_index(drop=True)
            )
            benchmarks.append(ModelBenchmark(name, round(wmape, 2), round(mape, 2), round(mae, 2), round(rmse, 2), round(r2, 3), preds, fi_df))
            fitted_models[name] = estimator

        benchmarks.sort(key=lambda b: b.rmse)
        best = benchmarks[0]

        eval_df = test_df[["Date", "Date_Key", "District_ID", "District_Name", "Year", "Month_Num", "Units_Sold"]].copy()
        eval_df["Predicted_Units"] = np.round(best.predictions, 1)
        eval_df["Residual"] = np.round(eval_df["Units_Sold"] - eval_df["Predicted_Units"], 1)

        return {
            "benchmarks": benchmarks,
            "best_name": best.name,
            "best_model": fitted_models[best.name],
            "fitted_models": fitted_models,
            "test_year": test_year,
            "eval_df": eval_df,
            "train_rows": len(train_df),
            "test_rows": len(test_df),
        }

    def forecast_next_12_months(
        self,
        panel: pd.DataFrame,
        model: Any,
        residual_std: float,
        temp_shock_c: float = 0.0,
        marketing_mult: float = 1.0,
        growth_pct: float = 0.0,
        model_label: str = "Best Model",
    ) -> pd.DataFrame:
        """Project next 12 months per district using latest climatology + interactive levers."""
        if panel.empty or model is None:
            return pd.DataFrame()

        last_date = pd.to_datetime(panel["Date"]).max()
        future_dates = pd.date_range(last_date + pd.offsets.MonthBegin(1), periods=12, freq="MS")

        # Seasonal baseline per district-month from historical data
        monthly_base = (
            panel.groupby(["District_ID", "District_Name", "Month_Num"], as_index=False)
            .agg(
                Season_Weight=("Season_Weight", "mean"),
                Heat_Score=("Heat_Score", "mean"),
                Temp_Anomaly=("Temp_Anomaly", "mean"),
                Relative_Humidity=("Relative_Humidity", "mean"),
                CII_Score=("CII_Score", "mean"),
                Spend_INR_K=("Spend_INR_K", "mean"),
                Hist_Units=("Units_Sold", "mean"),
            )
        )

        # Latest full-year units per district-month so Lag_12 preserves growth momentum (not depressed 5-yr avg)
        latest_year = int(panel["Year"].max())
        last_yr_lag = (
            panel[panel["Year"] == latest_year]
            .groupby(["District_ID", "Month_Num"], as_index=False)["Units_Sold"]
            .mean()
            .rename(columns={"Units_Sold": "Last_Yr_Units"})
        )
        monthly_base = monthly_base.merge(last_yr_lag, on=["District_ID", "Month_Num"], how="left")
        monthly_base["Last_Yr_Units"] = monthly_base["Last_Yr_Units"].fillna(monthly_base["Hist_Units"])

        # Latest Lag_1 seed per district
        latest_units = panel.sort_values("Date").groupby("District_ID")["Units_Sold"].last().to_dict()

        rows = []
        for fdate in future_dates:
            m = fdate.month
            sub = monthly_base[monthly_base["Month_Num"] == m].copy()
            if sub.empty:
                continue
            sub["Month_Sin"] = np.sin(2.0 * np.pi * m / 12.0)
            sub["Month_Cos"] = np.cos(2.0 * np.pi * m / 12.0)
            sub["Temp_Anomaly"] = sub["Temp_Anomaly"] + temp_shock_c
            sub["Heat_Score"] = np.clip(sub["Heat_Score"] + temp_shock_c * 4.5, 0.0, 100.0)
            sub["Spend_INR_K"] = sub["Spend_INR_K"] * marketing_mult
            sub["Lag_1_Units"] = sub["District_ID"].map(latest_units).fillna(sub["Last_Yr_Units"])
            sub["Lag_12_Units"] = sub["Last_Yr_Units"]

            X_fut = sub[FEATURE_COLS].values
            base_pred = np.clip(model.predict(X_fut), 0.0, None)
            # Apply commercial expansion uplift gently alongside ML response
            heat_elastic = 1.0 + max(-0.15, min(0.35, temp_shock_c * 0.045))
            mkt_elastic = 1.0 + (marketing_mult - 1.0) * 0.22
            adj_pred = np.clip(base_pred * (1.0 + growth_pct / 100.0) * heat_elastic * mkt_elastic, 0.0, None)

            band = max(1.0, residual_std) * 1.2816  # 80% prediction interval (P10-P90)
            for idx, (_, r) in enumerate(sub.iterrows()):
                p50 = float(adj_pred[idx])
                latest_units[r["District_ID"]] = p50
                rows.append({
                    "Date": fdate,
                    "Month_Num": m,
                    "District_ID": r["District_ID"],
                    "District_Name": r["District_Name"],
                    "P50_Units": round(p50, 1),
                    "P10_Units": round(max(0.0, p50 - band), 1),
                    "P90_Units": round(p50 + band, 1),
                    "Model": model_label,
                })
        return pd.DataFrame(rows)
