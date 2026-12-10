"""End-to-end integration tests for the pipeline orchestrator and SQL artifacts."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import pandas as pd

from src.config import PROJECT_ROOT
from src.pipeline import run_pipeline


class TestPipelineEndToEnd(unittest.TestCase):
    """Verify full Extract -> Transform -> Validate orchestration and SQL scripts."""

    def test_run_pipeline_skip_db_end_to_end(self) -> None:
        raw_df = pd.DataFrame(
            [
                {
                    "InvoiceNo": "536365",
                    "StockCode": "85123A",
                    "Description": "WHITE HEART HOLDER",
                    "Quantity": 6,
                    "InvoiceDate": "2010-12-01 08:26:00",
                    "UnitPrice": 2.55,
                    "CustomerID": 17850.0,
                    "Country": "United Kingdom",
                },
                {
                    "InvoiceNo": "536365",
                    "StockCode": "85123A",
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
                {
                    "InvoiceNo": "537432",
                    "StockCode": "35833G",
                    "Description": "damages",
                    "Quantity": -10,
                    "InvoiceDate": "2010-12-02 10:00:00",
                    "UnitPrice": 0.0,
                    "CustomerID": None,
                    "Country": "United Kingdom",
                },
            ]
        )

        with tempfile.TemporaryDirectory() as tmp_dir:
            csv_path = Path(tmp_dir) / "mini_retail.csv"
            raw_df.to_csv(csv_path, index=False)

            result = run_pipeline(raw_file=csv_path, save_artifacts=False, skip_db=True)

            self.assertEqual(result["extraction"]["row_count"], 4)
            self.assertEqual(result["transformation"]["accepted_rows"], 2)
            self.assertEqual(result["transformation"]["rejected_rows"], 2)
            self.assertTrue(result["validation"]["overall_passed"])
            self.assertEqual(result["validation"]["checks_passed"], 9)
            self.assertNotIn("load", result)

    def test_sql_scripts_exist_and_are_non_empty(self) -> None:
        sql_files = [
            PROJECT_ROOT / "sql" / "schema.sql",
            PROJECT_ROOT / "sql" / "validation_queries.sql",
            PROJECT_ROOT / "sql" / "analytics.sql",
            PROJECT_ROOT / "sql" / "powerbi_views.sql",
        ]
        for path in sql_files:
            self.assertTrue(path.exists(), f"Missing SQL file: {path}")
            content = path.read_text(encoding="utf-8").strip()
            self.assertGreater(len(content), 100, f"SQL file looks empty: {path}")


if __name__ == "__main__":
    unittest.main()
