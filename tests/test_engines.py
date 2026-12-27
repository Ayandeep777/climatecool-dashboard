"""Automated unit & integration tests for ClimateCool Control Tower engines."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from src.climate_engine import ClimateEngine
from src.data_loader import DataLoader, audit_dataset, filter_fact_tables
from src.dealer_engine import DealerEngine
from src.decision_engine import DecisionEngine
from src.demand_engine import DemandEngine
from src.elasticity_engine import ElasticityEngine
from src.financial_engine import FinancialEngine
from src.india_cities import build_pan_india_districts
from src.inventory_engine import InventoryEngine
from src.marketing_engine import MarketingEngine
from src.scenario_engine import ScenarioEngine, ScenarioParams
from src.sku_engine import SKUEngine
from src.warehouse import CURATED_SQL_QUERIES, SQLWarehouse
from src.weather_api import (
    WeatherAPI,
    compute_noaa_heat_index,
    compute_wet_bulb_temp,
    evaporative_cooling_efficacy,
)
from utils.helpers import classify_heat_trigger, format_currency


class TestClimateCoolEngines(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.loader = DataLoader()
        cls.data = cls.loader.load_all()
        cls.weather_api = WeatherAPI(api_key="", use_mock=True)
        cls.live_weather = cls.weather_api.fetch_all_districts_live(cls.data["DIM_DISTRICT"])

    def test_workbook_loaded_and_healthy(self) -> None:
        self.assertFalse(self.loader.is_sample, "Expected real Excel workbook in data/")
        audit = audit_dataset(self.data)
        self.assertEqual(len(audit), 10)
        self.assertTrue((audit["Duplicate PKs"] == 0).all(), f"Found duplicate PKs:\n{audit}")
        self.assertGreater(int(audit["Rows"].sum()), 10000)

    def test_filter_fact_tables(self) -> None:
        filtered = filter_fact_tables(self.data, years=[2026], states=["Rajasthan"])
        self.assertTrue((filtered["DIM_DISTRICT"]["State"] == "Rajasthan").all())
        self.assertTrue((filtered["DIM_DATE"]["Year"] == 2026).all())
        self.assertGreater(len(filtered["FACT_SALES"]), 0)

    def test_weather_physics_and_no_hardcoded_secret(self) -> None:
        hi = compute_noaa_heat_index(42.0, 35.0)
        self.assertGreater(hi, 42.0)
        tw = compute_wet_bulb_temp(42.0, 25.0)
        self.assertLess(tw, 30.0)
        eff_dry, lbl_dry = evaporative_cooling_efficacy(42.0, 22.0)
        eff_hum, lbl_hum = evaporative_cooling_efficacy(32.0, 82.0)
        self.assertGreater(eff_dry, eff_hum)
        self.assertIn("Optimal", lbl_dry)
        self.assertEqual(lbl_hum, "Humid-Constrained")
        self.assertEqual(classify_heat_trigger(heat_index=44.5), "RED")
        self.assertEqual(classify_heat_trigger(heat_index=39.0), "AMBER")
        self.assertEqual(classify_heat_trigger(heat_index=29.0), "NORMAL")
        src_text = (ROOT / "src" / "weather_api.py").read_text(encoding="utf-8")
        self.assertNotIn("4cca9dae", src_text, "Hardcoded API key must never remain in source")

    def test_climate_cii_simulator(self) -> None:
        eng = ClimateEngine(self.data["FACT_WEATHER"], self.data["DIM_DISTRICT"])
        sim = eng.simulate_cii(w_heat=60, w_humidity=20, w_urban=10, w_dist=5, w_ac_gap=5)
        self.assertEqual(len(sim), len(self.data["DIM_DISTRICT"]))
        self.assertTrue(((sim["Simulated_CII"] >= 0) & (sim["Simulated_CII"] <= 100)).all())
        self.assertIn("Launch_Wave", sim.columns)
        anom = eng.build_anomaly_matrix(year=2026)
        self.assertFalse(anom.empty)

    def test_demand_ml_benchmark_and_forecast(self) -> None:
        eng = DemandEngine(
            self.data["FACT_SALES"],
            self.data["FACT_WEATHER"],
            self.data["DIM_DISTRICT"],
            self.data["DIM_DATE"],
            self.data["FACT_MARKETING"],
        )
        panel = eng.build_panel()
        self.assertGreater(len(panel), 500)
        res = eng.train_and_benchmark(panel)
        self.assertNotIn("error", res)
        self.assertEqual(len(res["benchmarks"]), 3)
        fc = eng.forecast_next_12_months(panel, res["best_model"], residual_std=8.0, temp_shock_c=1.0)
        self.assertFalse(fc.empty)
        self.assertTrue((fc["P10_Units"] <= fc["P50_Units"]).all())
        self.assertTrue((fc["P50_Units"] <= fc["P90_Units"]).all())

    def test_inventory_buffers_and_rebalancing(self) -> None:
        eng = InventoryEngine(
            self.data["FACT_INVENTORY"],
            self.data["DIM_DISTRICT"],
            self.data["DIM_SKU"],
            self.data["FACT_WEATHER"],
        )
        snap = eng.get_latest_snapshot(live_weather_df=self.live_weather, base_safety_doc=30.0)
        self.assertFalse(snap.empty)
        self.assertIn("Target_DOC", snap.columns)
        self.assertTrue((snap["Target_DOC"] >= 30.0).all())
        transfers = eng.recommend_rebalancing(snap, max_transfers=10)
        self.assertIsInstance(transfers, pd.DataFrame)

    def test_sku_marketing_dealer_financials_scenarios(self) -> None:
        sku_eng = SKUEngine(self.data["DIM_SKU"], self.data["FACT_SALES"])
        card = sku_eng.build_sku_scorecard()
        self.assertEqual(len(card), len(self.data["DIM_SKU"]))
        recs = sku_eng.recommend_skus(43.0, 24.0, segment="Residential Mass", room_size_sqft=320)
        self.assertEqual(len(recs), len(self.data["DIM_SKU"]))
        self.assertGreaterEqual(recs.iloc[0]["Fit_Score"], recs.iloc[-1]["Fit_Score"])

        mkt_eng = MarketingEngine(self.data["FACT_MARKETING"], self.data["FACT_WEATHER"], self.data["DIM_DISTRICT"])
        pb = mkt_eng.build_campaign_playbook(self.live_weather)
        opt = mkt_eng.optimize_budget(pb, total_budget_lakhs=25.0)
        self.assertAlmostEqual(opt["Allocated_Budget_INR"].sum(), 25.0 * 1e5, delta=25.0)

        dlr_eng = DealerEngine(self.data["DIM_DEALER"], self.data["DIM_DISTRICT"])
        self.assertGreater(len(dlr_eng.get_district_coverage()), 0)

        fin_eng = FinancialEngine(self.data["FACT_SALES"], self.data["FACT_MARKETING"], self.data["FACT_INVENTORY"])
        base = fin_eng.get_financial_summary()
        self.assertGreater(base["gross_revenue"], 0)
        scen_eng = ScenarioEngine()
        bull = scen_eng.evaluate_pnl(base, ScenarioParams(volume_delta_pct=20.0))
        self.assertGreater(bull["net_revenue"], base["net_revenue"])
        self.assertIn("cogs", bull)
        self.assertGreater(bull["cogs"], 0)
        torn = scen_eng.tornado_sensitivity(base, swing_pct=10.0)
        self.assertEqual(len(torn), 4)

        alerts = DecisionEngine().generate_action_alerts(
            live_weather_df=self.live_weather,
            blended_roas=11.0,
            gross_margin_pct=base["gross_margin_pct"],
        )
        self.assertGreater(len(alerts), 0)
        self.assertEqual(format_currency(15_000_000), "₹1.50 Cr")

    def test_lp_optimizer_warehouse_and_elasticity(self) -> None:
        # LP Freight Optimizer
        inv_eng = InventoryEngine(
            self.data["FACT_INVENTORY"],
            self.data["DIM_DISTRICT"],
            self.data["DIM_SKU"],
            self.data["FACT_WEATHER"],
        )
        snap = inv_eng.get_latest_snapshot(live_weather_df=self.live_weather, base_safety_doc=30.0)
        transfers, stats = inv_eng.optimize_rebalancing_lp(snap, freight_rate_per_unit_km=1.65)
        self.assertEqual(stats["solver"], "SciPy HiGHS LP")
        self.assertGreaterEqual(stats["total_freight_inr"], 0.0)
        self.assertIsInstance(transfers, pd.DataFrame)

        # Read-only SQL Warehouse + injection/DDL guard
        wh = SQLWarehouse(self.data)
        try:
            for name, q in CURATED_SQL_QUERIES.items():
                df, ms, err = wh.execute_readonly(q)
                self.assertIsNone(err, f"Curated query '{name}' failed: {err}")
                self.assertGreater(len(df), 0, f"Curated query '{name}' returned 0 rows")
            _, _, err_bad = wh.execute_readonly("DROP TABLE FACT_SALES;")
            self.assertIsNotNone(err_bad)
        finally:
            wh.close()

        # Heat Elasticity & Parametric Price Optimizer
        el_eng = ElasticityEngine(self.data["DIM_SKU"], self.data["FACT_SALES"], self.data["FACT_WEATHER"])
        he = el_eng.estimate_heat_elasticity()
        self.assertEqual(len(he), len(self.data["DIM_SKU"]))
        curve, psum = el_eng.simulate_price_curve("SKU_002", price_elasticity=-1.45)
        self.assertFalse(curve.empty)
        self.assertGreaterEqual(psum["opt_profit_inr"], psum["base_profit_inr"])

    def test_pan_india_60_plus_cities_registry(self) -> None:
        expanded = build_pan_india_districts(self.data["DIM_DISTRICT"], include_expansion=True)
        self.assertGreaterEqual(len(expanded), 60, f"Expected 60+ cities, got {len(expanded)}")
        self.assertGreaterEqual(expanded["State"].nunique(), 20)
        self.assertEqual(expanded["District_ID"].duplicated().sum(), 0)
        self.assertEqual(expanded["District_Name"].str.lower().duplicated().sum(), 0)
        self.assertTrue(expanded["Latitude"].between(6.0, 37.5).all())
        self.assertTrue(expanded["Longitude"].between(68.0, 98.0).all())
        lw = self.weather_api.fetch_all_districts_live(expanded)
        self.assertEqual(len(lw), len(expanded))


if __name__ == "__main__":
    unittest.main()
