"""Acceptance checks for the PSA pipeline, CPI fallback, and DS routes."""

import json
import unittest
from unittest.mock import patch

import requests
from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend import ds_pipeline as ds, ds_routes, macro


class PipelineTests(unittest.TestCase):
    def test_all_locations_and_deciles_have_complete_finite_benchmarks(self):
        data = ds.load_psa_fies()
        self.assertEqual(len(data.raw), 5658)
        self.assertEqual(len(data.locations), 138)
        self.assertIn("City of Las Pi\u00f1as", data.locations)
        self.assertIn("City of Para\u00f1aque", data.locations)
        self.assertFalse(data.subcategories.duplicated([ds.REGION_COL, "group_clean"]).any())
        mapped = [g for groups in ds.KEEPR_TO_PSA_GROUPS.values() for g in groups]
        self.assertEqual(len(mapped), len(set(mapped)))
        self.assertEqual(set(mapped), set(data.major_groups.group_clean))
        for location in data.locations:
            for decile in ds.INCOME_COLUMNS:
                with self.subTest(location=location, decile=decile):
                    result = ds.get_region_benchmarks(location, decile)
                    json.dumps(result, allow_nan=False)
                    self.assertAlmostEqual(
                        sum(result["keepr_category_benchmarks"].values()),
                        result["major_group_sum_pct"], places=5,
                    )
        self.assertEqual(ds.resolve_location(" philippines "), "PHILIPPINES")
        self.assertEqual(ds.get_region_benchmarks()["keepr_category_benchmarks"]["Food"], 40.9)


class MacroTests(unittest.TestCase):
    def setUp(self):
        macro.clear_macro_cache()
        self.addCleanup(macro.clear_macro_cache)

    def test_latest_non_null_year_and_inflation_math(self):
        result = macro._parse_world_bank_response([{}, [
            {"date": "2025", "value": None},
            {"date": "2023", "value": 5.98},
            {"date": "2024", "value": 3.2},
        ]])
        self.assertEqual(result["cpi_year"], 2024)
        self.assertEqual([row["year"] for row in result["history"]], [2023, 2024])
        erosion = macro.compute_inflation_erosion(1000, 3.2)
        self.assertEqual(erosion["erosion_php"], 32)
        self.assertEqual(erosion["real_value_php"], 968.99)

    def test_cold_offline_fallback_is_cached_and_recovers(self):
        with patch.object(macro.requests, "get", side_effect=requests.Timeout) as get:
            self.assertTrue(macro.get_macro_benchmarks()["is_cached_fallback"])
            self.assertTrue(macro.get_macro_benchmarks()["is_cached_fallback"])
            self.assertEqual(get.call_count, 1)
            self.assertEqual(get.call_args.kwargs["timeout"], 1.0)
        with patch.object(macro.requests, "get") as get:
            get.return_value.json.return_value = [{}, [{"date": "2024", "value": 3.2}]]
            with patch.object(macro.time, "monotonic", return_value=macro._cached_at + 16):
                self.assertFalse(macro.get_macro_benchmarks()["is_cached_fallback"])

    def test_stale_success_survives_outage(self):
        with patch.object(macro.requests, "get") as get:
            get.return_value.json.return_value = [{}, [{"date": "2025", "value": 1.66}]]
            self.assertFalse(macro.get_macro_benchmarks()["is_cached_fallback"])
        with patch.object(macro.requests, "get", side_effect=requests.Timeout):
            result = macro.get_macro_benchmarks(force_refresh=True)
            self.assertTrue(result["is_cached_fallback"])
            self.assertEqual(result["cpi_year"], 2025)


class DsRoutesTests(unittest.TestCase):
    def test_offline_routes_and_transaction_accounting(self):
        app = FastAPI()
        app.include_router(ds_routes.router)
        macro.clear_macro_cache()
        self.addCleanup(macro.clear_macro_cache)
        with patch.object(macro.requests, "get", side_effect=requests.Timeout):
            with TestClient(app) as client:
                for route in ("locations", "benchmarks", "macro-benchmarks", "insights"):
                    with self.subTest(route=route):
                        self.assertEqual(client.get(f"/api/ds/{route}").status_code, 200)
                self.assertEqual(client.get("/api/ds/locations").json()["count"], 138)
                for selector in ("region=invalid", "decile=invalid"):
                    self.assertEqual(client.get(f"/api/ds/benchmarks?{selector}").status_code, 400)
                empty = client.post("/api/ds/analyze-live", json={}).json()
                self.assertEqual(empty["source"], "dataset_fallback")
                result = client.post("/api/ds/analyze-live", json={"transactions": [
                    {"name": "[Food] Lunch", "amount": 320},
                    {"name": "Unknown merchant", "amount": 80},
                    {"name": "Allowance", "amount": 1000, "type": "income"},
                ]}).json()
                self.assertEqual(result["total_expense_php"], 400)
                self.assertEqual(result["total_income_php"], 1000)
                self.assertEqual(result["category_comparison"][0]["user_share_pct"], 80)
                self.assertTrue(result["macro"]["is_cached_fallback"])
                self.assertIn("/api/ds/analyze-live", client.get("/openapi.json").json()["paths"])


if __name__ == "__main__":
    unittest.main()
