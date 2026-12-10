"""End-to-end batch ETL pipeline orchestrator.

Coordinates extraction, cleaning/transformation, quality-gate validation,
and idempotent MySQL loading.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

from src.config import DEFAULT_RAW_FILE, setup_logging
from src.database.load import load_to_mysql
from src.ingestion.extract import extract_raw_data
from src.transformation.transform import transform_sales_data
from src.validation.validate import validate_sales_data


def run_pipeline(
    raw_file: Path | str | None = None,
    save_artifacts: bool = True,
    skip_db: bool = False,
) -> dict[str, Any]:
    """Execute the full Extract -> Transform -> Validate -> Load pipeline."""
    logger = setup_logging()
    source_path = Path(raw_file) if raw_file is not None else DEFAULT_RAW_FILE
    logger.info("=== Starting End-to-End Sales ETL Pipeline ===")

    raw_df, extract_stats = extract_raw_data(source_path, save_stats=save_artifacts)
    accepted_df, rejected_df, transform_summary = transform_sales_data(
        raw_df, save_outputs=save_artifacts
    )
    validation_report = validate_sales_data(
        accepted_df,
        rejected_df=rejected_df,
        expected_input_rows=extract_stats.row_count,
        save_report=save_artifacts,
        strict=True,
    )

    result: dict[str, Any] = {
        "extraction": extract_stats.to_dict(),
        "transformation": transform_summary.to_dict(),
        "validation": validation_report.to_dict(),
    }

    if not skip_db:
        load_summary = load_to_mysql(
            accepted_df=accepted_df,
            source_file=str(source_path),
            extracted_count=extract_stats.row_count,
            rejected_count=transform_summary.rejected_rows,
        )
        result["load"] = load_summary.to_dict()
    else:
        logger.info("Skipping MySQL load step (--skip-db enabled)")

    logger.info("=== End-to-End Sales ETL Pipeline Finished ===")
    return result


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run the End-to-End Sales Data Engineering Pipeline."
    )
    parser.add_argument(
        "--raw-file",
        type=str,
        default=None,
        help="Optional path to raw .xlsx or .csv dataset (defaults to data/raw/Online Retail.xlsx).",
    )
    parser.add_argument(
        "--skip-db",
        action="store_true",
        help="Run Extract, Transform, and Validate without loading into MySQL.",
    )
    args = parser.parse_args()

    summary = run_pipeline(raw_file=args.raw_file, save_artifacts=True, skip_db=args.skip_db)
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
