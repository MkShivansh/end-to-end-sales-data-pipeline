"""Data cleaning, standardization, and feature engineering module.

Implements deterministic, auditable transformations on raw UCI Online Retail
transactions, separating accepted records from rejected records with explicit
business justification codes.
"""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd

from src.config import (
    LOGS_DIR,
    PROCESSED_DATA_DIR,
    REJECTED_DATA_DIR,
    ensure_runtime_directories,
    setup_logging,
)

# Stock codes that represent operational fees, postage, discounts, or samples
# rather than physical retail merchandise. Kept in fact_sales but flagged via
# item_category so analysts can analyze both total billed and merchandise revenue.
NON_MERCHANDISE_STOCK_CODES: frozenset[str] = frozenset(
    {
        "POST",
        "DOT",
        "M",
        "C2",
        "D",
        "S",
        "BANK CHARGES",
        "AMAZONFEE",
        "CRUK",
        "PADS",
        "B",
    }
)


@dataclass(frozen=True)
class TransformationSummary:
    """Audit metrics summarizing accepted, rejected, and derived metrics."""

    input_rows: int
    accepted_rows: int
    rejected_rows: int
    rejection_breakdown: dict[str, int]
    sale_rows: int
    cancellation_rows: int
    guest_customer_rows: int
    registered_customer_rows: int
    merchandise_rows: int
    service_or_fee_rows: int
    gross_sales_revenue: float
    cancellation_revenue_impact: float
    net_revenue: float

    def to_dict(self) -> dict[str, Any]:
        """Convert summary dataclass to a JSON-serializable dictionary."""
        return asdict(self)


def identify_and_separate_duplicates(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Separate exact duplicate rows while preserving the first occurrence.

    Exact duplicates are detected across the raw columns before description
    standardization so genuine multi-line purchases with differing quantities
    or descriptions are never collapsed accidentally.
    """
    dup_mask = df.duplicated(keep="first")
    rejected_dups = df.loc[dup_mask].copy()
    if not rejected_dups.empty:
        rejected_dups["rejection_reason"] = "EXACT_DUPLICATE_ROW"

    deduped = df.loc[~dup_mask].copy().reset_index(drop=True)
    return deduped, rejected_dups


def _collapse_whitespace(text: object) -> object:
    """Normalize internal and surrounding whitespace on non-null strings."""
    if pd.isna(text):
        return pd.NA
    cleaned = re.sub(r"\s+", " ", str(text)).strip().upper()
    return cleaned if cleaned else pd.NA


def standardize_types_and_formats(df: pd.DataFrame) -> pd.DataFrame:
    """Convert raw columns to consistent types and standardized text formats."""
    work = df.copy()

    # Preserve original raw text fields for deterministic hashing and auditing.
    work["raw_stock_code"] = work["StockCode"].astype("string")
    work["raw_description"] = work["Description"].astype("string")

    # Normalize InvoiceNo and StockCode casing because MySQL's default collation
    # is case-insensitive and raw data contains mixed-case duplicates like 15056bl/15056BL.
    work["InvoiceNo"] = (
        work["InvoiceNo"].astype("string").str.strip().str.upper()
    )
    work["StockCode"] = (
        work["StockCode"].astype("string").str.strip().str.upper()
    )
    work["Country"] = work["Country"].astype("string").str.strip()

    work["clean_description"] = work["Description"].map(_collapse_whitespace).astype("string")

    work["InvoiceDate"] = pd.to_datetime(work["InvoiceDate"], errors="coerce")
    work["Quantity"] = pd.to_numeric(work["Quantity"], errors="coerce")
    work["UnitPrice"] = pd.to_numeric(work["UnitPrice"], errors="coerce")

    # Convert CustomerID from float-like numbers (e.g., 17850.0) into clean integer
    # strings, and map missing IDs to 'GUEST' instead of dropping ~25% of valid sales.
    numeric_cust = pd.to_numeric(work["CustomerID"], errors="coerce")
    is_valid_cust = numeric_cust.notna() & (numeric_cust % 1 == 0) & (numeric_cust > 0)
    work["is_registered_customer"] = is_valid_cust.astype(bool)
    work["CustomerID"] = np.where(
        is_valid_cust,
        numeric_cust.fillna(0).astype("int64").astype(str),
        "GUEST",
    )

    return work


def classify_and_filter_records(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply explicit business rules to separate valid records from anomalies."""
    work = df.copy()
    reasons = pd.Series(pd.NA, index=work.index, dtype="string")

    # Rule 1: Core required fields must be present and properly typed.
    is_whole_quantity = work["Quantity"].notna() & ((work["Quantity"] % 1) == 0)
    missing_core = (
        work["InvoiceNo"].isna()
        | (work["InvoiceNo"] == "")
        | work["StockCode"].isna()
        | (work["StockCode"] == "")
        | work["InvoiceDate"].isna()
        | ~is_whole_quantity
        | work["UnitPrice"].isna()
        | work["Country"].isna()
        | (work["Country"] == "")
    )
    reasons = reasons.mask(missing_core, "MISSING_OR_INVALID_REQUIRED_FIELD")

    # Rule 2: 'A'-prefixed invoices represent bad-debt accounting adjustments, not sales.
    is_accounting_adj = reasons.isna() & work["InvoiceNo"].str.startswith("A", na=False)
    reasons = reasons.mask(is_accounting_adj, "ACCOUNTING_ADJUSTMENT")

    # Rule 3: Negative/zero quantities without a 'C' invoice prefix are warehouse
    # write-offs/stock adjustments (observed with UnitPrice=0), not customer returns.
    is_cancellation_inv = work["InvoiceNo"].str.startswith("C", na=False)
    is_non_canc_non_pos_qty = (
        reasons.isna() & ~is_cancellation_inv & (work["Quantity"] <= 0)
    )
    reasons = reasons.mask(
        is_non_canc_non_pos_qty, "NON_CANCELLATION_NON_POSITIVE_QUANTITY"
    )

    # Rule 4: Cancelled invoices ('C' prefix) must carry a negative quantity.
    is_invalid_canc_qty = (
        reasons.isna() & is_cancellation_inv & (work["Quantity"] >= 0)
    )
    reasons = reasons.mask(is_invalid_canc_qty, "INVALID_CANCELLATION_QUANTITY")

    # Rule 5: Zero or negative unit prices carry no valid retail pricing.
    is_invalid_price = reasons.isna() & (work["UnitPrice"] <= 0)
    reasons = reasons.mask(is_invalid_price, "INVALID_UNIT_PRICE")

    # Rule 6: Surviving records must have a non-empty product description.
    is_missing_desc = reasons.isna() & (
        work["clean_description"].isna() | (work["clean_description"] == "")
    )
    reasons = reasons.mask(is_missing_desc, "MISSING_DESCRIPTION")

    rejected_mask = reasons.notna()
    rejected = work.loc[rejected_mask].copy()
    rejected["rejection_reason"] = reasons.loc[rejected_mask]

    accepted = work.loc[~rejected_mask].copy().reset_index(drop=True)
    if accepted.empty:
        accepted["transaction_type"] = pd.Series(dtype="string")
        accepted["is_cancellation"] = pd.Series(dtype="bool")
        accepted["item_category"] = pd.Series(dtype="string")
        return accepted, rejected

    canc_flags = accepted["InvoiceNo"].str.startswith("C", na=False)
    accepted["is_cancellation"] = canc_flags.astype(bool)
    accepted["transaction_type"] = np.where(canc_flags, "CANCELLATION", "SALE")
    accepted["item_category"] = np.where(
        accepted["StockCode"].isin(NON_MERCHANDISE_STOCK_CODES),
        "SERVICE_OR_FEE",
        "MERCHANDISE",
    )

    return accepted, rejected


def standardize_product_descriptions(df: pd.DataFrame) -> pd.DataFrame:
    """Assign one deterministic canonical description per StockCode.

    Because the raw data contains multiple descriptions for the same StockCode,
    we choose the most frequent cleaned description (breaking ties alphabetically)
    for dim_product consistency while preserving raw_description on the line.
    """
    if df.empty:
        result = df.copy()
        result["product_description"] = pd.Series(dtype="string")
        return result

    result = df.copy()
    counts = (
        result.groupby(["StockCode", "clean_description"], dropna=True)
        .size()
        .reset_index(name="freq")
        .sort_values(
            by=["StockCode", "freq", "clean_description"],
            ascending=[True, False, True],
        )
    )
    canonical_map = counts.drop_duplicates(subset=["StockCode"], keep="first").set_index(
        "StockCode"
    )["clean_description"]

    result["product_description"] = result["StockCode"].map(canonical_map).astype("string")
    return result


def _compute_transaction_line_ids(df: pd.DataFrame) -> pd.Series:
    """Build deterministic SHA-256 line identifiers from business attributes.

    We include raw_description alongside normalized identifiers so lines on the
    same invoice that differed only in raw description remain distinct, and add
    an intra-group occurrence counter as a safety net against hash collisions.
    """
    if df.empty:
        return pd.Series(dtype="string")

    date_iso = df["InvoiceDate"].dt.strftime("%Y-%m-%dT%H:%M:%S")
    price_str = df["UnitPrice"].map(lambda x: f"{x:.4f}")
    raw_desc = df["raw_description"].fillna("")

    key_tuples = zip(
        df["InvoiceNo"].astype(str),
        df["StockCode"].astype(str),
        raw_desc.astype(str),
        df["Quantity"].astype("int64").astype(str),
        date_iso.astype(str),
        price_str.astype(str),
        df["CustomerID"].astype(str),
        df["Country"].astype(str),
    )
    base_strings = ["|".join(parts) for parts in key_tuples]

    # Track occurrence index for identical attribute tuples so the ID is always unique.
    seen: dict[str, int] = {}
    line_ids: list[str] = []
    for base in base_strings:
        occ = seen.get(base, 0) + 1
        seen[base] = occ
        payload = f"{base}#{occ}"
        line_ids.append(hashlib.sha256(payload.encode("utf-8")).hexdigest())

    return pd.Series(line_ids, index=df.index, dtype="string")


def derive_metrics_and_keys(df: pd.DataFrame) -> pd.DataFrame:
    """Compute monetary measures, calendar attributes, and deterministic keys."""
    result = df.copy()
    if result.empty:
        for col in (
            "line_revenue",
            "abs_line_amount",
            "date_key",
            "invoice_date_only",
            "invoice_year",
            "invoice_quarter",
            "invoice_month",
            "invoice_day",
            "invoice_day_of_week",
            "transaction_line_id",
        ):
            result[col] = pd.Series(dtype="object")
        return result

    result["Quantity"] = result["Quantity"].astype("int64")
    # Preserve 4 decimal places because valid items like PADS/BANK CHARGES cost 0.001.
    result["UnitPrice"] = result["UnitPrice"].round(4)
    result["line_revenue"] = (result["Quantity"] * result["UnitPrice"]).round(4)
    result["abs_line_amount"] = (result["Quantity"].abs() * result["UnitPrice"]).round(4)

    result["date_key"] = result["InvoiceDate"].dt.strftime("%Y%m%d").astype("int64")
    result["invoice_date_only"] = result["InvoiceDate"].dt.strftime("%Y-%m-%d")
    result["invoice_year"] = result["InvoiceDate"].dt.year.astype("int64")
    result["invoice_quarter"] = result["InvoiceDate"].dt.quarter.astype("int64")
    result["invoice_month"] = result["InvoiceDate"].dt.month.astype("int64")
    result["invoice_day"] = result["InvoiceDate"].dt.day.astype("int64")
    result["invoice_day_of_week"] = result["InvoiceDate"].dt.day_name()

    result["transaction_line_id"] = _compute_transaction_line_ids(result)
    return result


def save_transformation_outputs(
    accepted_df: pd.DataFrame,
    rejected_df: pd.DataFrame,
    summary: TransformationSummary,
    processed_path: Path | None = None,
    rejected_path: Path | None = None,
) -> tuple[Path, Path]:
    """Persist accepted, rejected, and summary artifacts to their respective zones."""
    ensure_runtime_directories()
    out_processed = processed_path or (PROCESSED_DATA_DIR / "cleaned_sales.csv")
    out_rejected = rejected_path or (REJECTED_DATA_DIR / "rejected_sales.csv")

    accepted_df.to_csv(out_processed, index=False)
    rejected_df.to_csv(out_rejected, index=False)

    summary_path = LOGS_DIR / "transformation_stats.json"
    summary_path.write_text(json.dumps(summary.to_dict(), indent=2), encoding="utf-8")
    return out_processed, out_rejected


def transform_sales_data(
    raw_df: pd.DataFrame,
    save_outputs: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, TransformationSummary]:
    """Run the complete cleaning, classification, and enrichment workflow."""
    logger = setup_logging()
    input_rows = int(len(raw_df))
    logger.info("Starting transformation on %d raw rows", input_rows)

    deduped_df, rejected_dups = identify_and_separate_duplicates(raw_df)
    standardized_df = standardize_types_and_formats(deduped_df)
    accepted_df, rejected_rules = classify_and_filter_records(standardized_df)
    accepted_df = standardize_product_descriptions(accepted_df)
    accepted_df = derive_metrics_and_keys(accepted_df)

    # Combine duplicate rejections and rule-based rejections into one audit trail.
    rejected_frames = [frame for frame in (rejected_dups, rejected_rules) if not frame.empty]
    if rejected_frames:
        rejected_df = pd.concat(rejected_frames, ignore_index=True)
    else:
        rejected_df = pd.DataFrame(columns=[*raw_df.columns, "rejection_reason"])

    # Rename columns to clean snake_case analytical schema names on accepted output.
    accepted_df = accepted_df.rename(
        columns={
            "InvoiceNo": "invoice_no",
            "StockCode": "stock_code",
            "Quantity": "quantity",
            "InvoiceDate": "invoice_timestamp",
            "UnitPrice": "unit_price",
            "CustomerID": "customer_id",
            "Country": "country",
        }
    )

    ordered_columns = [
        "transaction_line_id",
        "invoice_no",
        "stock_code",
        "product_description",
        "clean_description",
        "raw_description",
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
    ]
    accepted_df = accepted_df[ordered_columns]

    rejection_breakdown = (
        rejected_df["rejection_reason"].value_counts().to_dict()
        if not rejected_df.empty
        else {}
    )
    rejection_breakdown = {str(k): int(v) for k, v in rejection_breakdown.items()}

    sales_mask = accepted_df["transaction_type"] == "SALE"
    canc_mask = accepted_df["transaction_type"] == "CANCELLATION"

    summary = TransformationSummary(
        input_rows=input_rows,
        accepted_rows=int(len(accepted_df)),
        rejected_rows=int(len(rejected_df)),
        rejection_breakdown=rejection_breakdown,
        sale_rows=int(sales_mask.sum()),
        cancellation_rows=int(canc_mask.sum()),
        guest_customer_rows=int((~accepted_df["is_registered_customer"]).sum()),
        registered_customer_rows=int(accepted_df["is_registered_customer"].sum()),
        merchandise_rows=int((accepted_df["item_category"] == "MERCHANDISE").sum()),
        service_or_fee_rows=int((accepted_df["item_category"] == "SERVICE_OR_FEE").sum()),
        gross_sales_revenue=round(float(accepted_df.loc[sales_mask, "line_revenue"].sum()), 2),
        cancellation_revenue_impact=round(
            float(accepted_df.loc[canc_mask, "line_revenue"].sum()), 2
        ),
        net_revenue=round(float(accepted_df["line_revenue"].sum()), 2),
    )

    logger.info(
        "Transformation complete: %d accepted (%d sales, %d cancellations), %d rejected | Net revenue: %.2f",
        summary.accepted_rows,
        summary.sale_rows,
        summary.cancellation_rows,
        summary.rejected_rows,
        summary.net_revenue,
    )

    if save_outputs:
        processed_path, rejected_path = save_transformation_outputs(
            accepted_df, rejected_df, summary
        )
        logger.info("Saved processed data to %s", processed_path)
        logger.info("Saved rejected data to %s", rejected_path)

    return accepted_df, rejected_df, summary


if __name__ == "__main__":
    from src.ingestion.extract import extract_raw_data

    raw, _ = extract_raw_data()
    _, _, tx_summary = transform_sales_data(raw, save_outputs=True)
    print(json.dumps(tx_summary.to_dict(), indent=2))
