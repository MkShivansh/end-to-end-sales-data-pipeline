"""Unit tests for the data validation quality gate (src/validation/validate.py)."""

from __future__ import annotations

import unittest

import pandas as pd

from src.transformation.transform import transform_sales_data
from src.validation.validate import DataValidationError, validate_sales_data


def _valid_transformed_fixture() -> tuple[pd.DataFrame, pd.DataFrame]:
    """Produce a valid transformed DataFrame and rejected DataFrame via transform."""
    raw = pd.DataFrame(
        [
            {
                "InvoiceNo": "536365",
                "StockCode": "85123A",
                "Description": "WHITE HANGING HEART",
                "Quantity": 6,
                "InvoiceDate": "2010-12-01 08:26:00",
                "UnitPrice": 2.55,
                "CustomerID": 17850.0,
                "Country": "United Kingdom",
            },
            {
                "InvoiceNo": "C536379",
                "StockCode": "D",
                "Description": "Discount",
                "Quantity": -1,
                "InvoiceDate": "2010-12-01 09:41:00",
                "UnitPrice": 27.50,
                "CustomerID": None,
                "Country": "United Kingdom",
            },
        ]
    )
    accepted, rejected, _ = transform_sales_data(raw, save_outputs=False)
    return accepted, rejected


class TestValidateSalesData(unittest.TestCase):
    """Test passing validation and explicit detection of every defect class."""

    def test_valid_dataset_passes_all_checks(self) -> None:
        accepted, rejected = _valid_transformed_fixture()
        report = validate_sales_data(
            accepted,
            rejected_df=rejected,
            expected_input_rows=2,
            save_report=False,
            strict=True,
        )
        self.assertTrue(report.overall_passed)
        self.assertEqual(report.checks_failed, 0)
        self.assertEqual(report.checks_passed, 9)

    def test_missing_column_fails_validation(self) -> None:
        accepted, _ = _valid_transformed_fixture()
        broken = accepted.drop(columns=["line_revenue"])

        report = validate_sales_data(broken, strict=False)
        self.assertFalse(report.overall_passed)
        self.assertEqual(report.checks[0].check_name, "required_columns")
        self.assertFalse(report.checks[0].passed)

    def test_duplicate_transaction_line_id_fails(self) -> None:
        accepted, _ = _valid_transformed_fixture()
        accepted.loc[1, "transaction_line_id"] = accepted.loc[0, "transaction_line_id"]

        with self.assertRaises(DataValidationError):
            validate_sales_data(accepted, strict=True)

    def test_revenue_mismatch_fails(self) -> None:
        accepted, _ = _valid_transformed_fixture()
        accepted.loc[0, "line_revenue"] = 9999.99

        report = validate_sales_data(accepted, strict=False)
        failed = {c.check_name for c in report.checks if not c.passed}
        self.assertIn("revenue_calculation", failed)

    def test_invalid_sale_quantity_and_price_fail(self) -> None:
        accepted, _ = _valid_transformed_fixture()
        accepted.loc[0, "quantity"] = -5
        accepted.loc[0, "unit_price"] = 0.0

        report = validate_sales_data(accepted, strict=False)
        failed = {c.check_name for c in report.checks if not c.passed}
        self.assertIn("valid_quantities", failed)
        self.assertIn("valid_prices", failed)

    def test_inconsistent_product_description_fails_referential_integrity(self) -> None:
        accepted, _ = _valid_transformed_fixture()
        accepted.loc[1, "stock_code"] = accepted.loc[0, "stock_code"]
        accepted.loc[1, "product_description"] = "CONFLICTING DESCRIPTION"

        report = validate_sales_data(accepted, strict=False)
        failed = {c.check_name for c in report.checks if not c.passed}
        self.assertIn("referential_integrity", failed)

    def test_reconciliation_mismatch_fails(self) -> None:
        accepted, rejected = _valid_transformed_fixture()
        report = validate_sales_data(
            accepted, rejected_df=rejected, expected_input_rows=99, strict=False
        )
        failed = {c.check_name for c in report.checks if not c.passed}
        self.assertIn("referential_integrity", failed)


if __name__ == "__main__":
    unittest.main()
