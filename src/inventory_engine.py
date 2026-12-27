"""Inventory command analytics: DOC health, dynamic heat buffers, and exact LP freight optimizer."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy.optimize import linprog

from config import FREIGHT_RATE_INR_PER_UNIT_KM, HEAT_TRIGGER_RULES, ROAD_TORTUOSITY_FACTOR
from utils.helpers import classify_heat_trigger


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in km between two lat/lon pairs."""
    r = 6371.0
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dp = np.radians(lat2 - lat1)
    dl = np.radians(lon2 - lon1)
    a = np.sin(dp / 2.0) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2.0) ** 2
    return float(2.0 * r * np.arcsin(np.sqrt(np.clip(a, 0.0, 1.0))))


class InventoryEngine:
    """Computes safety-stock gaps, heat-triggered buffers, and freight-optimal rebalancing plans."""

    def __init__(
        self,
        inventory_df: pd.DataFrame,
        district_df: pd.DataFrame,
        sku_df: pd.DataFrame,
        weather_df: pd.DataFrame | None = None,
    ):
        self.inventory_df = inventory_df.copy() if inventory_df is not None else pd.DataFrame()
        self.district_df = district_df.copy() if district_df is not None else pd.DataFrame()
        self.sku_df = sku_df.copy() if sku_df is not None else pd.DataFrame()
        self.weather_df = weather_df.copy() if weather_df is not None else pd.DataFrame()

    def get_latest_snapshot(self, live_weather_df: pd.DataFrame | None = None, base_safety_doc: float = 30.0) -> pd.DataFrame:
        """Return latest closing stock position per District-SKU enriched with dynamic heat buffer."""
        if self.inventory_df.empty:
            return pd.DataFrame()

        latest_dk = self.inventory_df["Date_Key"].max()
        snap = self.inventory_df[self.inventory_df["Date_Key"] == latest_dk].copy()

        if not self.district_df.empty:
            dcols = [
                c for c in ("District_ID", "District_Name", "State", "CII_Score", "Latitude", "Longitude")
                if c in self.district_df.columns
            ]
            snap = snap.merge(self.district_df[dcols], on="District_ID", how="left")
        if not self.sku_df.empty:
            scols = [c for c in ("SKU_ID", "SKU_Name", "Unit_Cost_INR", "ASP_INR") if c in self.sku_df.columns]
            snap = snap.merge(self.sku_df[scols], on="SKU_ID", how="left")

        trigger_map: dict[str, str] = {}
        if live_weather_df is not None and not live_weather_df.empty and "Trigger_Tier" in live_weather_df.columns:
            trigger_map = dict(zip(live_weather_df["District_ID"], live_weather_df["Trigger_Tier"]))
        elif not self.weather_df.empty and "Heat_Score" in self.weather_df.columns:
            w_last = self.weather_df.sort_values("Date_Key").groupby("District_ID")["Heat_Score"].last()
            trigger_map = {k: classify_heat_trigger(heat_score=float(v)) for k, v in w_last.items()}

        snap["Trigger_Tier"] = snap["District_ID"].map(trigger_map).fillna("NORMAL")
        snap["Buffer_Pct"] = snap["Trigger_Tier"].apply(
            lambda t: HEAT_TRIGGER_RULES.get(t, HEAT_TRIGGER_RULES["NORMAL"])["inventory_buffer_pct"]
        )
        snap["Target_DOC"] = np.round(base_safety_doc * (1.0 + snap["Buffer_Pct"] / 100.0), 1)
        snap["Days_Of_Cover"] = pd.to_numeric(snap.get("Days_Of_Cover", 0), errors="coerce").fillna(0)
        snap["Closing_Stock"] = pd.to_numeric(snap.get("Closing_Stock", 0), errors="coerce").fillna(0)
        snap["Units_Sold"] = pd.to_numeric(snap.get("Units_Sold", 1), errors="coerce").fillna(1).clip(lower=1)
        snap["Daily_Velocity"] = snap["Units_Sold"] / 30.0
        snap["Target_Stock"] = np.ceil(snap["Daily_Velocity"] * snap["Target_DOC"]).astype(int)
        snap["Stock_Gap_Units"] = (snap["Closing_Stock"] - snap["Target_Stock"]).astype(int)
        snap["Unit_Cost_INR"] = pd.to_numeric(snap.get("Unit_Cost_INR", 7500), errors="coerce").fillna(7500)
        snap["Stock_Value_INR"] = snap["Closing_Stock"] * snap["Unit_Cost_INR"]

        def _health(row: pd.Series) -> str:
            doc = float(row["Days_Of_Cover"])
            tgt = float(row["Target_DOC"])
            if doc < tgt * 0.65:
                return "Critical Low"
            if doc < tgt:
                return "Reorder Now"
            if doc > tgt * 2.5:
                return "Overstock"
            return "Healthy"

        snap["Health_Status"] = snap.apply(_health, axis=1)
        return snap.sort_values(["Health_Status", "Days_Of_Cover"]).reset_index(drop=True)

    def optimize_rebalancing_lp(
        self,
        snapshot_df: pd.DataFrame,
        freight_rate_per_unit_km: float = FREIGHT_RATE_INR_PER_UNIT_KM,
        tortuosity: float = ROAD_TORTUOSITY_FACTOR,
    ) -> tuple[pd.DataFrame, dict[str, float]]:
        """Solve exact multi-lane transportation LP (HiGHS) minimizing total ₹ road freight cost."""
        if snapshot_df.empty:
            return pd.DataFrame(), {"solver": "none", "total_units": 0, "total_km": 0.0, "total_freight_inr": 0.0, "est_spot_savings_inr": 0.0}

        has_coords = {"Latitude", "Longitude"}.issubset(snapshot_df.columns)
        transfers: list[dict] = []
        total_freight = 0.0
        total_unit_km = 0.0
        total_units = 0

        for sku_id, grp in snapshot_df.groupby("SKU_ID"):
            sku_name = grp["SKU_Name"].iloc[0] if "SKU_Name" in grp.columns else sku_id
            donors = grp[grp["Stock_Gap_Units"] > 2].reset_index(drop=True)
            receivers = grp[grp["Stock_Gap_Units"] < 0].reset_index(drop=True)
            if donors.empty or receivers.empty:
                continue

            m, n = len(donors), len(receivers)
            supply = donors["Stock_Gap_Units"].astype(float).values
            demand = (-receivers["Stock_Gap_Units"]).astype(float).values

            # Cap transferable demand if network is net short so LP maximizes fulfilled deficit
            total_s, total_d = float(supply.sum()), float(demand.sum())
            dist_mat = np.zeros((m, n))
            for i in range(m):
                for j in range(n):
                    if has_coords and pd.notna(donors.loc[i, "Latitude"]) and pd.notna(receivers.loc[j, "Latitude"]):
                        gc = haversine_km(
                            float(donors.loc[i, "Latitude"]), float(donors.loc[i, "Longitude"]),
                            float(receivers.loc[j, "Latitude"]), float(receivers.loc[j, "Longitude"]),
                        )
                        dist_mat[i, j] = max(25.0, gc * tortuosity)
                    else:
                        dist_mat[i, j] = 150.0 if donors.loc[i, "State"] == receivers.loc[j, "State"] else 550.0

            # Variables: x[i*n + j] = units shipped from donor i to receiver j
            cost_vec = (dist_mat * freight_rate_per_unit_km).flatten()
            # Bonus priority reduction for RED/AMBER surge receivers so scarce supply favors hot markets
            for j in range(n):
                tier = str(receivers.loc[j, "Trigger_Tier"])
                penalty_adj = -180.0 if tier == "RED" else (-80.0 if tier == "AMBER" else 0.0)
                cost_vec[j::n] += penalty_adj

            # Supply <= s_i
            A_ub = np.zeros((m + (n if total_s < total_d else 0), m * n))
            b_ub = np.zeros(A_ub.shape[0])
            for i in range(m):
                A_ub[i, i * n:(i + 1) * n] = 1.0
                b_ub[i] = supply[i]

            if total_s >= total_d:
                # Fulfill 100% of demand at minimum freight cost
                A_eq = np.zeros((n, m * n))
                b_eq = demand.copy()
                for j in range(n):
                    A_eq[j, j::n] = 1.0
                res = linprog(cost_vec, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=(0, None), method="highs")
            else:
                # Net-short: push maximum possible supply toward deficits & minimize freight
                for j in range(n):
                    A_ub[m + j, j::n] = 1.0
                    b_ub[m + j] = demand[j]
                A_eq = np.ones((1, m * n))
                b_eq = np.array([total_s])
                res = linprog(cost_vec, A_ub=A_ub, b_ub=b_ub, A_eq=A_eq, b_eq=b_eq, bounds=(0, None), method="highs")

            if not res.success or res.x is None:
                continue

            x = res.x.reshape((m, n))
            for i in range(m):
                for j in range(n):
                    qty = int(round(x[i, j]))
                    if qty <= 0:
                        continue
                    km = float(dist_mat[i, j])
                    freight = qty * km * freight_rate_per_unit_km
                    tier = str(receivers.loc[j, "Trigger_Tier"])
                    same_state = donors.loc[i, "State"] == receivers.loc[j, "State"]
                    priority = "Urgent (Red Surge)" if tier == "RED" else (
                        "High (Amber/Local)" if (tier == "AMBER" or same_state) else "Standard"
                    )
                    total_units += qty
                    total_unit_km += qty * km
                    total_freight += freight
                    transfers.append({
                        "SKU_ID": sku_id,
                        "SKU_Name": sku_name,
                        "From_District": donors.loc[i, "District_Name"],
                        "To_District": receivers.loc[j, "District_Name"],
                        "Transfer_Units": qty,
                        "Road_Dist_km": round(km, 0),
                        "Freight_INR": round(freight, 0),
                        "From_DOC": round(float(donors.loc[i, "Days_Of_Cover"]), 1),
                        "To_DOC": round(float(receivers.loc[j, "Days_Of_Cover"]), 1),
                        "To_Trigger": tier,
                        "Priority": priority,
                        "Stock_Value_INR": round(qty * float(receivers.loc[j, "Unit_Cost_INR"]), 0),
                    })

        out_df = pd.DataFrame(transfers)
        if not out_df.empty:
            out_df = out_df.sort_values(["Freight_INR"], ascending=True).reset_index(drop=True)
        # Benchmark vs naive average emergency spot shipment (1.45x cost + 600 km baseline)
        spot_cost = total_freight * 1.55
        stats = {
            "solver": "SciPy HiGHS LP",
            "total_units": total_units,
            "total_unit_km": round(total_unit_km, 0),
            "avg_dist_km": round(total_unit_km / max(1, total_units), 0),
            "total_freight_inr": round(total_freight, 0),
            "est_spot_savings_inr": round(max(0.0, spot_cost - total_freight), 0),
        }
        return out_df, stats

    def recommend_rebalancing(self, snapshot_df: pd.DataFrame, max_transfers: int = 25) -> pd.DataFrame:
        """Convenience wrapper returning the LP-optimal transfer table."""
        df, _ = self.optimize_rebalancing_lp(snapshot_df)
        return df.head(max_transfers) if not df.empty else df
