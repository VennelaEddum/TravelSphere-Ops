"""Focused tests for the independent Numerical Answer Verification Engine."""

import os
import sys
import unittest
from datetime import date
from decimal import Decimal

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from fastapi import HTTPException
from backend.numerical_verifier import verify_metric_claim, verify_claims, compute_reference_metrics


class NumericalVerificationTests(unittest.TestCase):
    def setUp(self):
        self.admin = {"userId": 1, "role": "Super Admin", "franchiseId": None, "branchId": None}
        self.staff = {"userId": 4, "role": "Staff", "franchiseId": 1, "branchId": 1}

    def test_01_exact_currency_verified(self):
        r = verify_metric_claim("revenue", 100000.0, Decimal("100000.00"), "ALL")
        self.assertEqual(r["status"], "VERIFIED")
        self.assertEqual(r["absolute_difference"], 0.0)

    def test_02_rounding_within_tolerance_verified(self):
        r = verify_metric_claim("revenue", 100000.5, Decimal("100000.00"), "ALL")
        self.assertEqual(r["status"], "VERIFIED")

    def test_03_currency_mismatch_detected(self):
        r = verify_metric_claim("revenue", 150000.0, Decimal("100000.00"), "ALL")
        self.assertEqual(r["status"], "MISMATCH")
        self.assertEqual(r["absolute_difference"], 50000.0)

    def test_04_exact_count_bookings_verified(self):
        r = verify_metric_claim("bookings", 42, Decimal("42"), "ALL")
        self.assertEqual(r["status"], "VERIFIED")

    def test_05_off_by_one_count_bookings_mismatch(self):
        r = verify_metric_claim("bookings", 43, Decimal("42"), "ALL")
        self.assertEqual(r["status"], "MISMATCH")

    def test_06_percentage_within_tolerance_verified(self):
        r = verify_metric_claim("cancellation_rate", 4.55, Decimal("4.50"), "ALL")
        self.assertEqual(r["status"], "VERIFIED")

    def test_07_percentage_mismatch_detected(self):
        r = verify_metric_claim("cancellation_rate", 12.0, Decimal("4.50"), "ALL")
        self.assertEqual(r["status"], "MISMATCH")

    def test_08_unsupported_metric_unverifiable(self):
        r = verify_metric_claim("customer_nps_score", 88.5, Decimal("88.5"), "ALL")
        self.assertEqual(r["status"], "UNVERIFIABLE")

    def test_09_missing_reference_unverifiable(self):
        r = verify_metric_claim("revenue", 5000.0, None, "2099-01-01 to 2099-01-31")
        self.assertEqual(r["status"], "UNVERIFIABLE")

    def test_10_missing_claim_not_applicable(self):
        r = verify_metric_claim("revenue", None, Decimal("100000.00"), "ALL")
        self.assertEqual(r["status"], "NOT_APPLICABLE")

    def test_11_zero_reference_and_zero_claim_verified(self):
        r = verify_metric_claim("expenses", 0, Decimal("0"), "ALL")
        self.assertEqual(r["status"], "VERIFIED")

    def test_12_zero_reference_nonzero_claim_mismatch(self):
        r = verify_metric_claim("expenses", 500, Decimal("0"), "ALL")
        self.assertEqual(r["status"], "MISMATCH")

    def test_13_live_db_verify_claims_super_admin(self):
        refs = compute_reference_metrics(self.admin)
        if refs["revenue"] is not None:
            res = verify_claims(
                self.admin,
                {"revenue": float(refs["revenue"]), "unsupported_metric": 123},
            )
            self.assertEqual(res["summary"]["verified"], 1)
            self.assertEqual(res["summary"]["unverifiable"], 1)

    def test_14_staff_denied_reference_metrics(self):
        with self.assertRaises(HTTPException) as ctx:
            compute_reference_metrics(self.staff)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_15_cross_branch_denied_for_manager(self):
        manager = {"userId": 3, "role": "Branch Manager", "franchiseId": 1, "branchId": 1}
        with self.assertRaises(HTTPException) as ctx:
            compute_reference_metrics(manager, branch_id=2)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_16_cross_franchise_denied_for_owner(self):
        owner = {"userId": 2, "role": "Franchise Owner", "franchiseId": 1, "branchId": None}
        with self.assertRaises(HTTPException) as ctx:
            compute_reference_metrics(owner, franchise_id=2)
        self.assertEqual(ctx.exception.status_code, 403)

    def test_17_empty_date_range_returns_unverifiable(self):
        res = verify_claims(
            self.admin,
            {"revenue": 1000.0},
            start_date=date(2099, 1, 1),
            end_date=date(2099, 1, 31),
        )
        self.assertEqual(res["results"][0]["status"], "UNVERIFIABLE")

    def test_18_nan_and_infinity_treated_as_not_applicable(self):
        for bad_val in (float("nan"), float("inf"), float("-inf"), "not-a-number"):
            r = verify_metric_claim("revenue", bad_val, Decimal("100.00"), "ALL")
            self.assertEqual(r["status"], "NOT_APPLICABLE")

    def test_19_negative_claim_against_positive_reference_mismatch(self):
        r = verify_metric_claim("revenue", -500.0, Decimal("1000.00"), "ALL")
        self.assertEqual(r["status"], "MISMATCH")


if __name__ == "__main__":
    unittest.main(verbosity=2)
