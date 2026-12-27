"""Pan-India 63-city expansion registry (22 core workbook districts + 41 live-network cities across 23 states/UTs)."""

from __future__ import annotations

import numpy as np
import pandas as pd

# Mapping of state -> geographical sales region
STATE_REGION_MAP: dict[str, str] = {
    "Delhi/NCR": "North",
    "Rajasthan": "North",
    "Uttar Pradesh": "North",
    "Haryana": "North",
    "Punjab": "North",
    "Uttarakhand": "North",
    "Himachal Pradesh": "North",
    "Jammu & Kashmir": "North",
    "Chandigarh": "North",
    "Gujarat": "West",
    "Maharashtra": "West",
    "Goa": "West",
    "Madhya Pradesh": "Central",
    "Chhattisgarh": "Central",
    "Telangana": "South",
    "Andhra Pradesh": "South",
    "Karnataka": "South",
    "Tamil Nadu": "South",
    "Kerala": "South",
    "West Bengal": "East",
    "Odisha": "East",
    "Bihar": "East",
    "Jharkhand": "East",
    "Assam": "Northeast",
}

# Tuple schema:
# (District_ID, District_Name, State, Pop_M, Urban_Pct, Base_Tmax_May, Base_RH_May,
#  Dist_Readiness, AC_Gap, Latitude, Longitude, Modelled_TAM_Cr)
EXPANSION_CITIES: list[tuple] = [
    # Gujarat (West)
    ("DIST_023", "Ahmedabad", "Gujarat", 8.05, 84.0, 42.8, 30.0, 88, 52, 23.0225, 72.5714, 185.0),
    ("DIST_024", "Surat", "Gujarat", 6.55, 79.7, 38.2, 58.0, 85, 48, 21.1702, 72.8311, 112.0),
    ("DIST_025", "Vadodara", "Gujarat", 4.17, 49.6, 41.2, 34.0, 82, 56, 22.3072, 73.1812, 86.0),
    ("DIST_026", "Rajkot", "Gujarat", 3.80, 58.2, 41.5, 36.0, 76, 61, 22.3039, 70.8022, 78.0),
    # Maharashtra (West)
    ("DIST_027", "Mumbai", "Maharashtra", 12.44, 100.0, 34.0, 74.0, 95, 35, 19.0760, 72.8777, 145.0),
    ("DIST_028", "Pune", "Maharashtra", 9.43, 61.0, 37.6, 36.0, 90, 44, 18.5204, 73.8567, 128.0),
    ("DIST_029", "Nagpur", "Maharashtra", 4.65, 68.3, 43.4, 24.0, 80, 66, 21.1458, 79.0882, 134.0),
    ("DIST_030", "Nashik", "Maharashtra", 6.11, 42.5, 38.5, 35.0, 74, 62, 19.9975, 73.7898, 74.0),
    ("DIST_031", "Chhatrapati Sambhajinagar", "Maharashtra", 3.70, 43.8, 40.9, 28.0, 71, 68, 19.8762, 75.3433, 69.0),
    # Goa (West)
    ("DIST_032", "Panaji", "Goa", 1.46, 62.2, 33.4, 76.0, 72, 46, 15.4909, 73.8278, 22.0),
    # Madhya Pradesh (Central)
    ("DIST_033", "Indore", "Madhya Pradesh", 3.28, 74.1, 41.4, 26.0, 84, 58, 22.7196, 75.8577, 104.0),
    ("DIST_034", "Bhopal", "Madhya Pradesh", 2.37, 80.9, 41.8, 25.0, 82, 60, 23.2599, 77.4126, 88.0),
    ("DIST_035", "Gwalior", "Madhya Pradesh", 2.03, 62.7, 43.2, 23.0, 70, 72, 26.2183, 78.1828, 79.0),
    ("DIST_036", "Jabalpur", "Madhya Pradesh", 2.46, 58.5, 42.0, 27.0, 73, 69, 23.1815, 79.9864, 72.0),
    # Chhattisgarh (Central)
    ("DIST_037", "Raipur", "Chhattisgarh", 4.06, 36.5, 42.6, 28.0, 74, 71, 21.2514, 81.6296, 84.0),
    # Telangana (South)
    ("DIST_038", "Hyderabad", "Telangana", 10.50, 92.5, 40.4, 34.0, 92, 42, 17.3850, 78.4867, 176.0),
    ("DIST_039", "Warangal", "Telangana", 3.51, 38.2, 41.5, 36.0, 75, 67, 17.9689, 79.5941, 62.0),
    # Andhra Pradesh (South)
    ("DIST_040", "Visakhapatnam", "Andhra Pradesh", 4.29, 47.5, 36.2, 69.0, 84, 54, 17.6868, 83.2185, 68.0),
    ("DIST_041", "Vijayawada", "Andhra Pradesh", 4.52, 40.8, 41.0, 52.0, 82, 58, 16.5062, 80.6480, 79.0),
    # Karnataka (South)
    ("DIST_042", "Bengaluru", "Karnataka", 12.76, 90.9, 34.2, 48.0, 96, 38, 12.9716, 77.5946, 132.0),
    ("DIST_043", "Mysuru", "Karnataka", 3.00, 41.5, 35.1, 46.0, 82, 55, 12.2958, 76.6394, 46.0),
    ("DIST_044", "Hubballi-Dharwad", "Karnataka", 1.85, 56.8, 37.8, 38.0, 76, 63, 15.3647, 75.1240, 41.0),
    # Tamil Nadu (South)
    ("DIST_045", "Chennai", "Tamil Nadu", 11.24, 88.2, 37.8, 66.0, 94, 40, 13.0827, 80.2707, 124.0),
    ("DIST_046", "Coimbatore", "Tamil Nadu", 3.46, 75.7, 35.9, 49.0, 88, 50, 11.0168, 76.9558, 56.0),
    ("DIST_047", "Madurai", "Tamil Nadu", 3.04, 60.8, 39.2, 44.0, 82, 59, 9.9252, 78.1198, 59.0),
    # Kerala (South)
    ("DIST_048", "Kochi", "Kerala", 3.28, 68.1, 32.8, 78.0, 96, 36, 9.9312, 76.2673, 44.0),
    ("DIST_049", "Thiruvananthapuram", "Kerala", 3.30, 53.7, 32.4, 79.0, 94, 39, 8.5241, 76.9366, 38.0),
    # West Bengal (East)
    ("DIST_050", "Kolkata", "West Bengal", 14.85, 76.0, 36.8, 68.0, 88, 49, 22.5726, 88.3639, 152.0),
    ("DIST_051", "Siliguri", "West Bengal", 1.85, 44.2, 34.1, 64.0, 72, 65, 26.7271, 88.3953, 33.0),
    # Odisha (East)
    ("DIST_052", "Bhubaneswar", "Odisha", 2.25, 58.6, 39.6, 56.0, 80, 62, 20.2961, 85.8245, 58.0),
    ("DIST_053", "Cuttack", "Odisha", 2.62, 28.0, 39.4, 57.0, 74, 68, 20.4625, 85.8830, 49.0),
    # Bihar (East)
    ("DIST_054", "Patna", "Bihar", 5.84, 43.1, 40.6, 46.0, 78, 74, 25.5941, 85.1376, 118.0),
    ("DIST_055", "Gaya", "Bihar", 4.39, 13.2, 42.1, 36.0, 66, 80, 24.7914, 85.0002, 64.0),
    # Jharkhand (East)
    ("DIST_056", "Ranchi", "Jharkhand", 2.91, 43.1, 38.8, 39.0, 74, 69, 23.3441, 85.3096, 56.0),
    ("DIST_057", "Jamshedpur", "Jharkhand", 2.29, 55.6, 40.8, 42.0, 76, 63, 22.8046, 86.2029, 52.0),
    # Assam (Northeast)
    ("DIST_058", "Guwahati", "Assam", 1.25, 82.8, 32.8, 76.0, 74, 66, 26.1445, 91.7362, 29.0),
    # North Expansion States / UTs
    ("DIST_059", "Dehradun", "Uttarakhand", 1.70, 55.5, 36.9, 41.0, 80, 57, 30.3165, 78.0322, 42.0),
    ("DIST_060", "Shimla", "Himachal Pradesh", 0.81, 24.7, 25.8, 46.0, 68, 75, 31.1048, 77.1734, 14.0),
    ("DIST_061", "Jammu", "Jammu & Kashmir", 1.53, 50.0, 39.8, 34.0, 78, 62, 32.7266, 74.8570, 48.0),
    ("DIST_062", "Srinagar", "Jammu & Kashmir", 1.24, 98.6, 26.5, 52.0, 65, 70, 34.0837, 74.7973, 18.0),
    ("DIST_063", "Chandigarh", "Chandigarh", 1.06, 97.3, 39.6, 36.0, 92, 40, 30.7333, 76.7794, 44.0),
]


def _score_expansion_city(df: pd.DataFrame) -> pd.DataFrame:
    """Compute consistent CII sub-scores matching the DIM_DISTRICT methodology."""
    out = df.copy()
    out["Urban_Pop_M"] = np.round(out["Pop_M"] * out["Urban_Pct"] / 100.0, 3)
    out["Heat_Intensity_Score"] = np.round(np.clip((out["Base_Tmax_May"] - 28.0) / 16.0 * 100.0, 10.0, 100.0), 1)
    out["Humidity_Suitability_Score"] = np.round(np.clip((82.0 - out["Base_RH_May"]) / 60.0 * 100.0, 10.0, 95.0), 1)
    out["Urban_Households_Score"] = np.round(np.clip(out["Urban_Pop_M"] / 12.0 * 100.0, 12.0, 100.0), 1)
    out["Category_Demand_Score"] = np.round(
        0.55 * out["Heat_Intensity_Score"] + 0.45 * out["AC_Gap"], 1
    )
    out["CII_Score"] = np.round(
        0.30 * out["Heat_Intensity_Score"]
        + 0.20 * out["Humidity_Suitability_Score"]
        + 0.20 * out["Urban_Households_Score"]
        + 0.15 * out["Dist_Readiness"]
        + 0.15 * out["AC_Gap"],
        2,
    )
    out["CII_Category"] = pd.cut(
        out["CII_Score"], bins=[-0.1, 49.99, 64.99, 100.1], labels=["Low", "Medium", "High"]
    ).astype(str)
    return out


def build_pan_india_districts(core_district_df: pd.DataFrame, include_expansion: bool = True) -> pd.DataFrame:
    """Combine the 22 workbook core districts with 41 Pan-India live-tracking cities (63 total)."""
    core = core_district_df.copy() if core_district_df is not None else pd.DataFrame()
    if not core.empty:
        core["Network_Tier"] = "Core Workbook (22)"
        core["Region"] = core["State"].map(STATE_REGION_MAP).fillna("North")

    if not include_expansion:
        return core

    cols = [
        "District_ID", "District_Name", "State", "Pop_M", "Urban_Pct",
        "Base_Tmax_May", "Base_RH_May", "Dist_Readiness", "AC_Gap",
        "Latitude", "Longitude", "Modelled_TAM_Cr",
    ]
    exp_df = pd.DataFrame(EXPANSION_CITIES, columns=cols)
    # Guard against duplicating a city name already present in core workbook
    if not core.empty and "District_Name" in core.columns:
        existing_names = set(core["District_Name"].str.lower().str.strip())
        exp_df = exp_df[~exp_df["District_Name"].str.lower().str.strip().isin(existing_names)].copy()

    exp_df = _score_expansion_city(exp_df)
    exp_df["Network_Tier"] = "Pan-India Live (41)"
    exp_df["Region"] = exp_df["State"].map(STATE_REGION_MAP).fillna("Other")

    combined = pd.concat([core, exp_df], ignore_index=True, sort=False)
    tot_tam = float(combined["Modelled_TAM_Cr"].sum()) if "Modelled_TAM_Cr" in combined.columns else 1.0
    combined["TAM_Share_Pct"] = np.round(combined["Modelled_TAM_Cr"] / max(1.0, tot_tam) * 100.0, 2)
    combined["CII_Rank"] = combined["CII_Score"].rank(ascending=False, method="min").astype(int)
    return combined.sort_values("CII_Rank").reset_index(drop=True)
