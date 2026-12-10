"""API regression checks; run with python -m unittest backend.test_ds_validation."""

import unittest
from unittest.mock import patch

from fastapi import FastAPI
from fastapi.testclient import TestClient

from backend.ds_routes import router
from backend.macro import _build_fallback_response


class LiveTransactionValidationTests(unittest.TestCase):
    def setUp(self):
        app = FastAPI()
        app.include_router(router)
        self.client = TestClient(app)
        fallback = patch(
            "backend.ds_routes.get_macro_benchmarks",
            return_value=_build_fallback_response(),
        )
        fallback.start()
        self.addCleanup(fallback.stop)
        self.addCleanup(self.client.close)

    def post_transaction(self, **changes):
        transaction = {"name": "[Food] Lunch", "amount": 320}
        transaction.update(changes)
        return self.client.post(
            "/api/ds/analyze-live", json={"transactions": [transaction]}
        )

    def test_invalid_values_are_rejected_at_the_correct_field(self):
        cases = [
            ("type", "typo"), ("type", ""),
            ("wallet_type", "typo"),
            ("amount", "Infinity"), ("amount", "-Infinity"),
            ("amount", "NaN"), ("amount", -1),
            ("name", ""), ("name", "   "),
            ("timestamp", "not-a-date"), ("timestamp", "2026-12-10"),
            ("timestamp", "2026-02-30T12:30:00"),
        ]
        for field, value in cases:
            with self.subTest(field=field, value=value):
                response = self.post_transaction(**{field: value})
                self.assertEqual(response.status_code, 422)
                self.assertEqual(
                    response.json()["detail"][0]["loc"],
                    ["body", "transactions", 0, field],
                )

    def test_valid_expenses_and_income_keep_correct_totals(self):
        for kind in ("expense", "income"):
            for wallet in ("solo", "group"):
                with self.subTest(kind=kind, wallet=wallet):
                    response = self.post_transaction(type=kind, wallet_type=wallet)
                    self.assertEqual(response.status_code, 200)
                    result = response.json()
                    self.assertEqual(result["total_expense_php"], 320 if kind == "expense" else 0)
                    self.assertEqual(result["total_income_php"], 320 if kind == "income" else 0)

    def test_optional_timestamps_and_flutter_formats(self):
        for value in (None, "2026-12-10T12:30:00.000", "2026-12-10T12:30:00Z", "2026-12-10T12:30:00+08:00"):
            with self.subTest(timestamp=value):
                self.assertEqual(self.post_transaction(timestamp=value).status_code, 200)

    def test_zero_amount_and_empty_transactions_remain_supported(self):
        self.assertEqual(self.post_transaction(amount=0).status_code, 200)
        response = self.client.post("/api/ds/analyze-live", json={})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["source"], "dataset_fallback")


if __name__ == "__main__":
    unittest.main()
