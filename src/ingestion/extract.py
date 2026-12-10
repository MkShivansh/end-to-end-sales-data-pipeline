"""Data extraction module for the UCI Online Retail dataset.

Reads raw CSV or Excel (.xlsx) files without modifying the original source,
verifies the expected schema, and captures ingestion metrics for auditing.
"""

from __future__ import annotations

import json
import time
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import pandas as pd

from src.config import (
    DEFAULT_RAW_FILE,
    EXPECTED_RAW_COLUMNS,
    LOGS_DIR,
    setup_logging,
)


@dataclass(frozen=True)
class ExtractionStats:
    """Summary metrics collected during raw data extraction."""

    source_file: str
    file_size_bytes: int
    row_count: int
    column_count: int
    columns: list[str]
    null_counts: dict[str, int]
    exact_duplicate_count: int
    date_min: str | None
    date_max: str | None
    extraction_duration_seconds: float
    extracted_at_utc: str

    def to_dict(self) -> dict[str, Any]:
        """Return metrics as a plain dictionary for JSON logging or audit storage."""
        return asdict(self)


def _read_source_file(path: Path) -> pd.DataFrame:
    """Read a raw .xlsx or .csv dataset while preserving identifier columns as text.

    Reading InvoiceNo and StockCode explicitly as strings prevents Pandas from
    dropping leading zeros or converting numeric-looking codes into floats.
    """
    suffix = path.suffix.lower()
    string_dtypes = {"InvoiceNo": "string", "StockCode": "string", "Country": "string"}

    if suffix in {".xlsx", ".xlsm"}:
        return pd.read_excel(path, dtype=string_dtypes, engine="openpyxl")
    if suffix == ".csv":
        return pd.read_csv(path, dtype=string_dtypes)

    raise ValueError(
        f"Unsupported raw file format '{suffix}' for {path.name}. "
        "Expected .xlsx or .csv."
    )


def _validate_raw_schema(df: pd.DataFrame, expected_columns: tuple[str, ...]) -> None:
    """Ensure every expected column exists before downstream processing begins."""
    missing = [col for col in expected_columns if col not in df.columns]
    if missing:
        raise ValueError(
            f"Raw dataset is missing required columns: {missing}. "
            f"Found columns: {list(df.columns)}"
        )


def _compute_stats(
    df: pd.DataFrame,
    source_path: Path,
    duration_seconds: float,
) -> ExtractionStats:
    """Compute non-mutating ingestion statistics for auditability and debugging."""
    parsed_dates = pd.to_datetime(df["InvoiceDate"], errors="coerce")
    valid_dates = parsed_dates.dropna()

    date_min = valid_dates.min().isoformat() if not valid_dates.empty else None
    date_max = valid_dates.max().isoformat() if not valid_dates.empty else None

    null_counts = {col: int(df[col].isna().sum()) for col in df.columns}
    exact_dups = int(df.duplicated(keep="first").sum())

    return ExtractionStats(
        source_file=str(source_path),
        file_size_bytes=int(source_path.stat().st_size),
        row_count=int(len(df)),
        column_count=int(len(df.columns)),
        columns=[str(col) for col in df.columns],
        null_counts=null_counts,
        exact_duplicate_count=exact_dups,
        date_min=date_min,
        date_max=date_max,
        extraction_duration_seconds=round(duration_seconds, 3),
        extracted_at_utc=datetime.now(timezone.utc).isoformat(),
    )


def extract_raw_data(
    file_path: Path | str | None = None,
    save_stats: bool = False,
) -> tuple[pd.DataFrame, ExtractionStats]:
    """Extract raw transactional data and collect ingestion statistics.

    Args:
        file_path: Optional path to the raw .xlsx or .csv file. Defaults to
            data/raw/Online Retail.xlsx.
        save_stats: When True, writes extraction_stats.json into logs/.

    Returns:
        A tuple of (raw_dataframe, ExtractionStats).
    """
    logger = setup_logging()
    source_path = Path(file_path) if file_path is not None else DEFAULT_RAW_FILE

    if not source_path.exists():
        logger.error("Raw dataset file not found at: %s", source_path)
        raise FileNotFoundError(f"Raw dataset file not found: {source_path}")

    logger.info("Starting raw data extraction from %s", source_path)
    start_time = time.perf_counter()

    df = _read_source_file(source_path)
    _validate_raw_schema(df, EXPECTED_RAW_COLUMNS)

    elapsed = time.perf_counter() - start_time
    stats = _compute_stats(df, source_path, elapsed)

    logger.info(
        "Extraction complete: %d rows, %d columns, %d exact duplicate rows in %.2fs",
        stats.row_count,
        stats.column_count,
        stats.exact_duplicate_count,
        stats.extraction_duration_seconds,
    )

    if save_stats:
        stats_path = LOGS_DIR / "extraction_stats.json"
        stats_path.write_text(json.dumps(stats.to_dict(), indent=2), encoding="utf-8")
        logger.info("Saved ingestion statistics to %s", stats_path)

    return df, stats


if __name__ == "__main__":
    _, extraction_stats = extract_raw_data(save_stats=True)
    print(json.dumps(extraction_stats.to_dict(), indent=2))
