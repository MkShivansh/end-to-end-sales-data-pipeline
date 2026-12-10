"""Unit tests for the raw data extraction module (src/ingestion/extract.py)."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.ingestion.extract import extract_raw_data


def _sample_raw_dataframe() -> pd.DataFrame:
    """Create a small representative DataFrame matching UCI Online Retail columns."""
    return pd.DataFrame(
        [
            {
                "InvoiceNo": "536365",
                "StockCode": "00123A",
                "Description": "WHITE HEART HOLDER",
                "Quantity": 6,
                "InvoiceDate": "2010-12-01 08:26:00",
                "UnitPrice": 2.55,
                "CustomerID": 17850.0,
                "Country": "United Kingdom",
            },
            # Exact duplicate of row 0 to test duplicate counting during ingestion.
            {
                "InvoiceNo": "536365",
                "StockCode": "00123A",
                "Description": "WHITE HEART HOLDER",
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


class TestExtractRawData(unittest.TestCase):
    """Verify schema validation, type preservation, and stats collection."""

    def test_extract_csv_preserves_string_codes_and_computes_stats(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            csv_path = Path(tmp_dir) / "sample_sales.csv"
            _sample_raw_dataframe().to_csv(csv_path, index=False)

            df, stats = extract_raw_data(csv_path, save_stats=False)

            self.assertEqual(len(df), 3)
            self.assertEqual(stats.row_count, 3)
            self.assertEqual(stats.column_count, 8)
            self.assertEqual(stats.exact_duplicate_count, 1)
            self.assertEqual(stats.null_counts["CustomerID"], 1)
            self.assertEqual(df.loc[0, "StockCode"], "00123A")
            self.assertEqual(df.loc[2, "InvoiceNo"], "C536379")

    def test_extract_xlsx_succeeds(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            xlsx_path = Path(tmp_dir) / "sample_sales.xlsx"
            _sample_raw_dataframe().to_excel(xlsx_path, index=False, engine="openpyxl")

            df, stats = extract_raw_data(xlsx_path, save_stats=False)

            self.assertEqual(len(df), 3)
            self.assertEqual(stats.exact_duplicate_count, 1)
            self.assertEqual(df.loc[0, "StockCode"], "00123A")

    def test_missing_file_raises_file_not_found(self) -> None:
        with self.assertRaises(FileNotFoundError):
            extract_raw_data(Path("data/raw/does_not_exist.xlsx"), save_stats=False)

    def test_missing_required_columns_raises_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            bad_csv = Path(tmp_dir) / "bad_schema.csv"
            pd.DataFrame({"InvoiceNo": ["536365"], "Quantity": [1]}).to_csv(
                bad_csv, index=False
            )

            with self.assertRaises(ValueError):
                extract_raw_data(bad_csv, save_stats=False)

    def test_unsupported_extension_raises_value_error(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            txt_path = Path(tmp_dir) / "sample.txt"
            txt_path.write_text("dummy", encoding="utf-8")

            with self.assertRaises(ValueError):
                extract_raw_data(txt_path, save_stats=False)


if __name__ == "__main__":
    unittest.main()
