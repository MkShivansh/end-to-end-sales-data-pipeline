"""Unit tests for MySQL configuration and Star Schema loading logic."""

from __future__ import annotations

import os
import tempfile
import unittest
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pandas as pd

from src.database.connection import MySQLConfig
from src.database.load import _upsert_dimensions, load_to_mysql
from src.transformation.transform import transform_sales_data


class _FakeCursor:
    """Minimal in-memory cursor recording SQL calls for deterministic unit testing."""

    def __init__(self, existing_fact_count: int = 0) -> None:
        self.executed: list[tuple[str, object]] = []
        self.fact_count = existing_fact_count
        self._last_query = ""
        self.raise_on_fact = False

    def execute(self, sql: str, params: object = None) -> None:
        self._last_query = sql.strip()
        self.executed.append((self._last_query, params))

    def executemany(self, sql: str, seq_params: list[tuple[object, ...]]) -> None:
        self._last_query = sql.strip()
        self.executed.append((self._last_query, list(seq_params)))
        if "INSERT INTO fact_sales" in sql:
            if self.raise_on_fact:
                raise RuntimeError("Simulated MySQL failure")
            # Simulate idempotent inserts: only increase count on first insert batch.
            if self.fact_count == 0:
                self.fact_count += len(seq_params)

    def fetchone(self) -> tuple[int]:
        if "SELECT COUNT(*) FROM fact_sales" in self._last_query:
            return (self.fact_count,)
        return (0,)

    def fetchall(self) -> list[tuple[str, int]]:
        if "FROM dim_product" in self._last_query:
            return [("85123A", 1)]
        if "FROM dim_customer" in self._last_query:
            return [("17850", 1), ("GUEST", 2)]
        if "FROM dim_country" in self._last_query:
            return [("United Kingdom", 1)]
        return []

    def close(self) -> None:
        pass


class _FakeConnection:
    """Fake MySQL connection wrapping _FakeCursor with commit/rollback tracking."""

    def __init__(self, cursor: _FakeCursor) -> None:
        self._cursor = cursor
        self.committed = False
        self.rolled_back = False

    def cursor(self) -> _FakeCursor:
        return self._cursor

    def commit(self) -> None:
        self.committed = True

    def rollback(self) -> None:
        self.rolled_back = True

    def close(self) -> None:
        pass


class TestMySQLConfigAndLoader(unittest.TestCase):
    """Validate .env config parsing, transactional loading, and failure auditing."""

    def test_mysql_config_rejects_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            env_file = Path(tmp_dir) / ".env"
            env_file.write_text(
                "MYSQL_HOST=localhost\n"
                "MYSQL_PORT=3306\n"
                "MYSQL_DATABASE=sales_dw\n"
                "MYSQL_USER=your_mysql_username\n"
                "MYSQL_PASSWORD=your_mysql_password\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {}, clear=True):
                with self.assertRaises(ValueError):
                    MySQLConfig.from_env(env_file)

    def test_mysql_config_loads_valid_env(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            env_file = Path(tmp_dir) / ".env"
            env_file.write_text(
                "MYSQL_HOST=localhost\n"
                "MYSQL_PORT=3306\n"
                "MYSQL_DATABASE=sales_dw\n"
                "MYSQL_USER=etl_user\n"
                "MYSQL_PASSWORD=secret123\n",
                encoding="utf-8",
            )
            with patch.dict(os.environ, {}, clear=True):
                cfg = MySQLConfig.from_env(env_file)
                self.assertEqual(cfg.user, "etl_user")
                self.assertEqual(cfg.port, 3306)
                self.assertEqual(cfg.database, "sales_dw")

    def test_load_to_mysql_idempotent_and_records_success(self) -> None:
        raw = pd.DataFrame(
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
                    "InvoiceNo": "536366",
                    "StockCode": "85123A",
                    "Description": "WHITE HEART HOLDER",
                    "Quantity": 2,
                    "InvoiceDate": "2010-12-01 09:00:00",
                    "UnitPrice": 2.55,
                    "CustomerID": None,
                    "Country": "United Kingdom",
                },
            ]
        )
        accepted, _, _ = transform_sales_data(raw, save_outputs=False)
        cfg = MySQLConfig("localhost", 3306, "sales_dw", "etl_user", "secret")

        fake_cursor = _FakeCursor(existing_fact_count=0)
        fake_conn = _FakeConnection(fake_cursor)

        @contextmanager
        def _fake_session(*_args: object, **_kwargs: object):
            yield fake_conn

        with (
            patch("src.database.load.database_session", side_effect=_fake_session),
            patch("src.database.load.get_connection", return_value=fake_conn),
        ):
            first_run = load_to_mysql(
                accepted,
                source_file="sample.xlsx",
                extracted_count=2,
                rejected_count=0,
                config=cfg,
                initialize_schema=False,
            )
            self.assertEqual(first_run.status, "SUCCESS")
            self.assertEqual(first_run.loaded_fact_count, 2)
            self.assertEqual(first_run.total_fact_rows_in_db, 2)

            # Second run on same data -> 0 new rows added (idempotent)
            second_run = load_to_mysql(
                accepted,
                source_file="sample.xlsx",
                extracted_count=2,
                rejected_count=0,
                config=cfg,
                initialize_schema=False,
            )
            self.assertEqual(second_run.loaded_fact_count, 0)
            self.assertEqual(second_run.total_fact_rows_in_db, 2)

    def test_load_to_mysql_rolls_back_and_records_failed_audit_on_error(self) -> None:
        raw = pd.DataFrame(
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
                }
            ]
        )
        accepted, _, _ = transform_sales_data(raw, save_outputs=False)
        cfg = MySQLConfig("localhost", 3306, "sales_dw", "etl_user", "secret")

        fake_cursor = _FakeCursor(existing_fact_count=0)
        fake_cursor.raise_on_fact = True
        fake_conn = _FakeConnection(fake_cursor)

        @contextmanager
        def _fake_session(*_args: object, **_kwargs: object):
            yield fake_conn

        with (
            patch("src.database.load.database_session", side_effect=_fake_session),
            patch("src.database.load.get_connection", return_value=fake_conn),
        ):
            with self.assertRaises(RuntimeError):
                load_to_mysql(
                    accepted,
                    source_file="sample.xlsx",
                    extracted_count=1,
                    rejected_count=0,
                    config=cfg,
                    initialize_schema=False,
                )

        self.assertTrue(fake_conn.rolled_back)
        audit_updates = [
            params
            for sql, params in fake_cursor.executed
            if "UPDATE pipeline_audit" in sql
        ]
        self.assertEqual(len(audit_updates), 1)
        self.assertEqual(audit_updates[0][2], "FAILED")

    def test_upsert_dimensions_fills_missing_calendar_dates(self) -> None:
        raw = pd.DataFrame(
            [
                {
                    "InvoiceNo": "536365",
                    "StockCode": "85123A",
                    "Description": "WHITE HEART HOLDER",
                    "Quantity": 2,
                    "InvoiceDate": "2010-12-01 08:26:00",
                    "UnitPrice": 2.55,
                    "CustomerID": 17850.0,
                    "Country": "United Kingdom",
                },
                {
                    "InvoiceNo": "536999",
                    "StockCode": "85123A",
                    "Description": "WHITE HEART HOLDER",
                    "Quantity": 1,
                    "InvoiceDate": "2010-12-05 10:00:00",
                    "UnitPrice": 2.55,
                    "CustomerID": 17850.0,
                    "Country": "United Kingdom",
                },
            ]
        )
        accepted, _, _ = transform_sales_data(raw, save_outputs=False)
        fake_cursor = _FakeCursor()

        _upsert_dimensions(fake_cursor, accepted, chunk_size=500)

        date_batches = [
            params
            for sql, params in fake_cursor.executed
            if "INSERT INTO dim_date" in sql
        ]
        self.assertEqual(len(date_batches), 1)
        inserted_dates = date_batches[0]
        self.assertEqual(len(inserted_dates), 5)
        self.assertEqual(
            [row[0] for row in inserted_dates],
            [20101201, 20101202, 20101203, 20101204, 20101205],
        )
        # 2010-12-04 (Saturday) and 2010-12-05 (Sunday) must have is_weekend=1
        self.assertEqual([row[7] for row in inserted_dates], [
            "Wednesday",
            "Thursday",
            "Friday",
            "Saturday",
            "Sunday",
        ])
        self.assertEqual([row[8] for row in inserted_dates], [0, 0, 0, 1, 1])


if __name__ == "__main__":
    unittest.main()
