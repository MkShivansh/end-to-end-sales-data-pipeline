"""Unit tests for data cleaning and transformation (src/transformation/transform.py)."""

from __future__ import annotations

import unittest

import pandas as pd

from src.transformation.transform import (
    identify_and_separate_duplicates,
    transform_sales_data,
)


def _build_mixed_raw_df() -> pd.DataFrame:
    """Build a controlled test dataset covering sales, cancellations, and anomalies."""
    return pd.DataFrame(
        [
            # 0: Valid registered sale
            {
                "InvoiceNo": "536365",
                "StockCode": "15056bl",
                "Description": "  edwardian parasol   black ",
                "Quantity": 6,
                "InvoiceDate": "2010-12-01 08:26:00",
                "UnitPrice": 2.55,
                "CustomerID": 17850.0,
                "Country": "United Kingdom",
            },
            # 1: Exact duplicate of row 0 -> rejected as EXACT_DUPLICATE_ROW
            {
                "InvoiceNo": "536365",
                "StockCode": "15056bl",
                "Description": "  edwardian parasol   black ",
                "Quantity": 6,
                "InvoiceDate": "2010-12-01 08:26:00",
                "UnitPrice": 2.55,
                "CustomerID": 17850.0,
                "Country": "United Kingdom",
            },
            # 2: Same StockCode (uppercase) with variant description, guest checkout
            {
                "InvoiceNo": "536366",
                "StockCode": "15056BL",
                "Description": "EDWARDIAN PARASOL BLACK",
                "Quantity": 2,
                "InvoiceDate": "2010-12-01 09:00:00",
                "UnitPrice": 2.55,
                "CustomerID": None,
                "Country": "United Kingdom",
            },
            # 3: Valid cancellation ('C' prefix, negative quantity, positive unit price)
            {
                "InvoiceNo": "C536379",
                "StockCode": "D",
                "Description": "Discount",
                "Quantity": -1,
                "InvoiceDate": "2010-12-01 09:41:00",
                "UnitPrice": 27.50,
                "CustomerID": 14527.0,
                "Country": "United Kingdom",
            },
            # 4: Non-C negative quantity (warehouse write-off) -> rejected
            {
                "InvoiceNo": "537432",
                "StockCode": "35833G",
                "Description": "damages",
                "Quantity": -43,
                "InvoiceDate": "2010-12-06 10:00:00",
                "UnitPrice": 0.0,
                "CustomerID": None,
                "Country": "United Kingdom",
            },
            # 5: Zero UnitPrice positive qty -> rejected
            {
                "InvoiceNo": "536414",
                "StockCode": "22139",
                "Description": None,
                "Quantity": 56,
                "InvoiceDate": "2010-12-01 11:52:00",
                "UnitPrice": 0.0,
                "CustomerID": None,
                "Country": "United Kingdom",
            },
            # 6: Bad debt accounting adjustment ('A' prefix) -> rejected
            {
                "InvoiceNo": "A563186",
                "StockCode": "B",
                "Description": "Adjust bad debt",
                "Quantity": 1,
                "InvoiceDate": "2011-08-12 14:51:00",
                "UnitPrice": -11062.06,
                "CustomerID": None,
                "Country": "United Kingdom",
            },
            # 7: Small unit price (0.001) to test 4-decimal precision preservation
            {
                "InvoiceNo": "550193",
                "StockCode": "PADS",
                "Description": "PADS TO MATCH ALL CUSHIONS",
                "Quantity": 1,
                "InvoiceDate": "2011-04-15 11:00:00",
                "UnitPrice": 0.001,
                "CustomerID": 13952.0,
                "Country": "United Kingdom",
            },
        ]
    )


class TestTransformSalesData(unittest.TestCase):
    """Validate cleaning rules, deterministic IDs, revenue math, and rejections."""

    def test_exact_duplicate_separation(self) -> None:
        raw = _build_mixed_raw_df()
        deduped, rejected = identify_and_separate_duplicates(raw)
        self.assertEqual(len(deduped), 7)
        self.assertEqual(len(rejected), 1)
        self.assertEqual(rejected.iloc[0]["rejection_reason"], "EXACT_DUPLICATE_ROW")

    def test_transform_separates_accepted_and_rejected_with_reasons(self) -> None:
        raw = _build_mixed_raw_df()
        accepted, rejected, summary = transform_sales_data(raw, save_outputs=False)

        self.assertEqual(summary.input_rows, 8)
        self.assertEqual(summary.accepted_rows, 4)
        self.assertEqual(summary.rejected_rows, 4)
        self.assertEqual(summary.accepted_rows + summary.rejected_rows, summary.input_rows)

        self.assertEqual(
            summary.rejection_breakdown,
            {
                "EXACT_DUPLICATE_ROW": 1,
                "NON_CANCELLATION_NON_POSITIVE_QUANTITY": 1,
                "INVALID_UNIT_PRICE": 1,
                "ACCOUNTING_ADJUSTMENT": 1,
            },
        )

        # Verify StockCode uppercasing and canonical description unification
        stock_15056 = accepted[accepted["stock_code"] == "15056BL"]
        self.assertEqual(len(stock_15056), 2)
        self.assertTrue(
            (stock_15056["product_description"] == "EDWARDIAN PARASOL BLACK").all()
        )

        # Verify guest customer handling
        guest_rows = accepted[accepted["customer_id"] == "GUEST"]
        self.assertEqual(len(guest_rows), 1)
        self.assertFalse(bool(guest_rows.iloc[0]["is_registered_customer"]))

        # Verify service/fee flagging for D and PADS
        self.assertEqual(summary.merchandise_rows, 2)
        self.assertEqual(summary.service_or_fee_rows, 2)

        # Verify revenue calculations: (6*2.55) + (2*2.55) + (1*0.001) = 20.401, minus 27.50 = -7.099
        self.assertAlmostEqual(summary.gross_sales_revenue, 20.40, places=2)
        self.assertAlmostEqual(summary.cancellation_revenue_impact, -27.50, places=2)
        self.assertAlmostEqual(summary.net_revenue, -7.10, places=2)

        # Verify 0.001 price line revenue was not rounded away to 0.00
        pads_row = accepted[accepted["stock_code"] == "PADS"].iloc[0]
        self.assertAlmostEqual(float(pads_row["line_revenue"]), 0.001, places=4)

        # Verify deterministic line ID uniqueness and repeatability
        accepted_rerun, _, _ = transform_sales_data(raw, save_outputs=False)
        self.assertEqual(accepted["transaction_line_id"].nunique(), len(accepted))
        self.assertListEqual(
            accepted["transaction_line_id"].tolist(),
            accepted_rerun["transaction_line_id"].tolist(),
        )


if __name__ == "__main__":
    unittest.main()
