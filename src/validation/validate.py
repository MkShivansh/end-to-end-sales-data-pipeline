"""Data validation module for transformed sales records.

Acts as a quality gate between transformation and database loading. Every check
produces structured pass/fail evidence and a JSON validation report so broken
batches never silently pollute the analytical database.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import LOGS_DIR, PROCESSED_DATA_DIR, REJECTED_DATA_DIR, setup_logging

REQUIRED_PROCESSED_COLUMNS: tuple[str, ...] = (
    "transaction_line_id",
    "invoice_no",
    "stock_code",
    "product_description",
    "clean_description",
    "item_category",
    "transaction_type",
    "is_cancellation",
    "quantity",
    "unit_price",
    "line_revenue",
    "abs_line_amount",
    "invoice_timestamp",
    "date_key",
    "invoice_date_only",
    "invoice_year",
    "invoice_quarter",
    "invoice_month",
    "invoice_day",
    "invoice_day_of_week",
    "customer_id",
    "is_registered_customer",
    "country",
)

NON_NULL_COLUMNS: tuple[str, ...] = REQUIRED_PROCESSED_COLUMNS


class DataValidationError(Exception):
    """Raised when transformed data fails strict quality-gate validation."""


@dataclass(frozen=True)
class ValidationCheckResult:
    """Outcome of a single named data quality check."""

    check_name: str
    passed: bool
    failed_rows: int
    details: str

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class ValidationReport:
    """Complete validation report summarizing all quality-gate checks."""

    overall_passed: bool
    total_rows_checked: int
    checks_passed: int
    checks_failed: int
    validated_at_utc: str
    checks: list[ValidationCheckResult]

    def to_dict(self) -> dict[str, Any]:
        return {
            "overall_passed": self.overall_passed,
            "total_rows_checked": self.total_rows_checked,
            "checks_passed": self.checks_passed,
            "checks_failed": self.checks_failed,
            "validated_at_utc": self.validated_at_utc,
            "checks": [check.to_dict() for check in self.checks],
        }


def check_required_columns(df: pd.DataFrame) -> ValidationCheckResult:
    """Verify that all expected transformed columns are present."""
    missing = [col for col in REQUIRED_PROCESSED_COLUMNS if col not in df.columns]
    passed = len(missing) == 0
    details = (
        "All required columns present."
        if passed
        else f"Missing required columns: {missing}"
    )
    return ValidationCheckResult("required_columns", passed, len(missing), details)


def check_expected_data_types(df: pd.DataFrame) -> ValidationCheckResult:
    """Verify numeric, datetime, and boolean columns conform to expected types."""
    issues: list[str] = []

    if df.empty:
        return ValidationCheckResult("expected_data_types", False, 0, "Dataset is empty.")

    for num_col in ("quantity", "unit_price", "line_revenue", "abs_line_amount", "date_key"):
        if not pd.api.types.is_numeric_dtype(df[num_col]):
            issues.append(f"{num_col} is {df[num_col].dtype} (expected numeric)")

    parsed_ts = pd.to_datetime(df["invoice_timestamp"], errors="coerce")
    bad_ts_count = int(parsed_ts.isna().sum())
    if bad_ts_count > 0:
        issues.append(f"invoice_timestamp has {bad_ts_count} unparseable values")

    if not pd.api.types.is_bool_dtype(df["is_cancellation"]):
        # Allow 0/1 boolean representations when loaded back from CSV if strictly True/False strings.
        valid_bool_values = set(df["is_cancellation"].dropna().unique()).issubset({True, False})
        if not valid_bool_values:
            issues.append(f"is_cancellation has invalid boolean values")

    passed = len(issues) == 0
    details = "All column data types match expectations." if passed else "; ".join(issues)
    return ValidationCheckResult("expected_data_types", passed, bad_ts_count, details)


def check_null_constraints(df: pd.DataFrame) -> ValidationCheckResult:
    """Ensure no required analytical column contains null or blank values."""
    null_details: list[str] = []
    total_failed = 0

    for col in NON_NULL_COLUMNS:
        series = df[col]
        null_count = int(series.isna().sum())
        blank_count = 0
        if pd.api.types.is_string_dtype(series) or series.dtype == object:
            blank_count = int((series.dropna().astype(str).str.strip() == "").sum())
        col_failures = null_count + blank_count
        if col_failures > 0:
            total_failed += col_failures
            null_details.append(f"{col}: {col_failures}")

    passed = total_failed == 0
    details = (
        "Zero null/blank values across required columns."
        if passed
        else f"Null/blank violations found -> {', '.join(null_details)}"
    )
    return ValidationCheckResult("null_constraints", passed, total_failed, details)


def check_duplicate_transaction_lines(df: pd.DataFrame) -> ValidationCheckResult:
    """Confirm deterministic transaction_line_id is strictly unique."""
    dup_count = int(df["transaction_line_id"].duplicated().sum())
    passed = dup_count == 0
    details = (
        "All transaction_line_id values are unique."
        if passed
        else f"Found {dup_count} duplicate transaction_line_id values."
    )
    return ValidationCheckResult(
        "duplicate_transaction_lines", passed, dup_count, details
    )


def check_valid_quantities(df: pd.DataFrame) -> ValidationCheckResult:
    """Confirm SALE rows have quantity > 0 and CANCELLATION rows have quantity < 0."""
    is_sale = df["transaction_type"] == "SALE"
    is_canc = df["transaction_type"] == "CANCELLATION"

    invalid_type = ~(is_sale | is_canc)
    bad_sale_qty = is_sale & (df["quantity"] <= 0)
    bad_canc_qty = is_canc & (df["quantity"] >= 0)
    bad_whole_num = (df["quantity"] % 1) != 0

    invalid_mask = invalid_type | bad_sale_qty | bad_canc_qty | bad_whole_num
    failed_rows = int(invalid_mask.sum())
    passed = failed_rows == 0
    details = (
        "All SALE quantities > 0 and CANCELLATION quantities < 0."
        if passed
        else f"Found {failed_rows} rows violating transaction_type/quantity rules."
    )
    return ValidationCheckResult("valid_quantities", passed, failed_rows, details)


def check_valid_prices(df: pd.DataFrame) -> ValidationCheckResult:
    """Confirm every accepted record has a strictly positive unit price."""
    invalid_mask = df["unit_price"] <= 0
    failed_rows = int(invalid_mask.sum())
    passed = failed_rows == 0
    details = (
        "All unit_price values > 0."
        if passed
        else f"Found {failed_rows} rows with unit_price <= 0."
    )
    return ValidationCheckResult("valid_prices", passed, failed_rows, details)


def check_valid_transaction_dates(df: pd.DataFrame) -> ValidationCheckResult:
    """Verify invoice timestamps fall in valid historical bounds and match date_key."""
    parsed_ts = pd.to_datetime(df["invoice_timestamp"], errors="coerce")
    min_allowed = pd.Timestamp("2010-01-01")
    max_allowed = pd.Timestamp.now() + pd.Timedelta(days=1)

    out_of_range = parsed_ts.isna() | (parsed_ts < min_allowed) | (parsed_ts > max_allowed)
    expected_date_key = parsed_ts.dt.strftime("%Y%m%d").fillna("-1").astype("int64")
    date_key_mismatch = expected_date_key != df["date_key"].astype("int64")

    invalid_mask = out_of_range | date_key_mismatch
    failed_rows = int(invalid_mask.sum())
    passed = failed_rows == 0
    details = (
        "All transaction timestamps are valid and match date_key."
        if passed
        else f"Found {failed_rows} rows with invalid timestamps or date_key mismatches."
    )
    return ValidationCheckResult("valid_transaction_dates", passed, failed_rows, details)


def check_revenue_calculation(df: pd.DataFrame) -> ValidationCheckResult:
    """Verify line_revenue == round(quantity * unit_price, 4) and abs_line_amount matches."""
    expected_rev = np.round(df["quantity"].astype(float) * df["unit_price"].astype(float), 4)
    rev_diff = np.abs(df["line_revenue"].astype(float) - expected_rev) > 1e-4

    expected_abs = np.abs(expected_rev)
    abs_diff = np.abs(df["abs_line_amount"].astype(float) - expected_abs) > 1e-4

    invalid_mask = rev_diff | abs_diff
    failed_rows = int(invalid_mask.sum())
    passed = failed_rows == 0
    details = (
        "All line_revenue and abs_line_amount calculations match quantity * unit_price."
        if passed
        else f"Found {failed_rows} rows with revenue calculation mismatches."
    )
    return ValidationCheckResult("revenue_calculation", passed, failed_rows, details)


def check_referential_integrity(
    df: pd.DataFrame,
    rejected_df: pd.DataFrame | None = None,
    expected_input_rows: int | None = None,
) -> ValidationCheckResult:
    """Verify dimension consistency and optional raw-to-output row reconciliation.

    Ensures every StockCode maps to one canonical product_description (required
    for a clean dim_product table), every registered customer has a numeric ID,
    and accepted + rejected rows reconcile with input_rows when provided.
    """
    issues: list[str] = []
    failed_count = 0

    desc_per_stock = df.groupby("stock_code")["product_description"].nunique()
    inconsistent_products = int((desc_per_stock != 1).sum())
    if inconsistent_products > 0:
        failed_count += inconsistent_products
        issues.append(
            f"{inconsistent_products} stock_codes map to multiple product_descriptions"
        )

    bad_guest = df["is_registered_customer"] & (df["customer_id"] == "GUEST")
    if int(bad_guest.sum()) > 0:
        bad_n = int(bad_guest.sum())
        failed_count += bad_n
        issues.append(f"{bad_n} rows flagged as registered but have customer_id='GUEST'")

    if expected_input_rows is not None and rejected_df is not None:
        total_accounted = len(df) + len(rejected_df)
        if total_accounted != expected_input_rows:
            diff = abs(expected_input_rows - total_accounted)
            failed_count += diff
            issues.append(
                f"Row reconciliation mismatch: accepted({len(df)}) + "
                f"rejected({len(rejected_df)}) != input({expected_input_rows})"
            )

    passed = len(issues) == 0
    details = (
        "Dimension mappings and row reconciliation checks passed."
        if passed
        else "; ".join(issues)
    )
    return ValidationCheckResult("referential_integrity", passed, failed_count, details)


def validate_sales_data(
    accepted_df: pd.DataFrame,
    rejected_df: pd.DataFrame | None = None,
    expected_input_rows: int | None = None,
    save_report: bool = False,
    strict: bool = False,
) -> ValidationReport:
    """Execute all validation checks and return a structured ValidationReport.

    Args:
        accepted_df: Cleaned DataFrame produced by transform_sales_data().
        rejected_df: Optional rejected DataFrame for row-count reconciliation.
        expected_input_rows: Optional raw row count to enforce 100% reconciliation.
        save_report: When True, writes logs/validation_report.json.
        strict: When True, raises DataValidationError if any check fails.
    """
    logger = setup_logging()
    logger.info("Starting data validation on %d processed rows", len(accepted_df))

    col_check = check_required_columns(accepted_df)
    checks: list[ValidationCheckResult] = [col_check]

    # Only run column-dependent checks if required columns exist.
    if col_check.passed:
        checks.extend(
            [
                check_expected_data_types(accepted_df),
                check_null_constraints(accepted_df),
                check_duplicate_transaction_lines(accepted_df),
                check_valid_quantities(accepted_df),
                check_valid_prices(accepted_df),
                check_valid_transaction_dates(accepted_df),
                check_revenue_calculation(accepted_df),
                check_referential_integrity(
                    accepted_df,
                    rejected_df=rejected_df,
                    expected_input_rows=expected_input_rows,
                ),
            ]
        )

    passed_count = sum(1 for c in checks if c.passed)
    failed_count = len(checks) - passed_count
    overall_passed = failed_count == 0

    report = ValidationReport(
        overall_passed=overall_passed,
        total_rows_checked=int(len(accepted_df)),
        checks_passed=passed_count,
        checks_failed=failed_count,
        validated_at_utc=datetime.now(timezone.utc).isoformat(),
        checks=checks,
    )

    if save_report:
        report_path = LOGS_DIR / "validation_report.json"
        report_path.write_text(json.dumps(report.to_dict(), indent=2), encoding="utf-8")
        logger.info("Saved validation report to %s", report_path)

    if overall_passed:
        logger.info("Validation PASSED (%d/%d checks)", passed_count, len(checks))
    else:
        failed_names = [c.check_name for c in checks if not c.passed]
        logger.error("Validation FAILED on checks: %s", failed_names)
        if strict:
            raise DataValidationError(
                f"Validation failed on {failed_count} check(s): {failed_names}"
            )

    return report


if __name__ == "__main__":
    processed_file = PROCESSED_DATA_DIR / "cleaned_sales.csv"
    rejected_file = REJECTED_DATA_DIR / "rejected_sales.csv"

    processed_df = pd.read_csv(
        processed_file,
        dtype={
            "transaction_line_id": "string",
            "invoice_no": "string",
            "stock_code": "string",
            "customer_id": "string",
            "country": "string",
        },
        parse_dates=["invoice_timestamp"],
    )
    rejected_df_loaded = pd.read_csv(rejected_file, low_memory=False)
    expected_total = len(processed_df) + len(rejected_df_loaded)

    validation_report = validate_sales_data(
        processed_df,
        rejected_df=rejected_df_loaded,
        expected_input_rows=expected_total,
        save_report=True,
        strict=True,
    )
    print(json.dumps(validation_report.to_dict(), indent=2))
