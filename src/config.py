"""Central configuration and logging setup for the sales ETL pipeline."""

from __future__ import annotations

import logging
import os
from pathlib import Path

# Resolve paths relative to the repository root so scripts work regardless of
# which working directory the user runs Python from.
PROJECT_ROOT: Path = Path(__file__).resolve().parent.parent

DATA_DIR: Path = PROJECT_ROOT / "data"
RAW_DATA_DIR: Path = DATA_DIR / "raw"
PROCESSED_DATA_DIR: Path = DATA_DIR / "processed"
REJECTED_DATA_DIR: Path = DATA_DIR / "rejected"
LOGS_DIR: Path = PROJECT_ROOT / "logs"

DEFAULT_RAW_FILE: Path = RAW_DATA_DIR / "Online Retail.xlsx"

# Expected source columns from the UCI Online Retail Dataset.
EXPECTED_RAW_COLUMNS: tuple[str, ...] = (
    "InvoiceNo",
    "StockCode",
    "Description",
    "Quantity",
    "InvoiceDate",
    "UnitPrice",
    "CustomerID",
    "Country",
)


def ensure_runtime_directories() -> None:
    """Create runtime data and log directories if they do not exist yet."""
    for directory in (RAW_DATA_DIR, PROCESSED_DATA_DIR, REJECTED_DATA_DIR, LOGS_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def load_env_file(env_path: Path | None = None) -> dict[str, str]:
    """Load key=value pairs from a local .env file into os.environ if unset.

    We use a lightweight parser using Python's standard library so the pipeline
    does not require an extra dependency just to read simple .env files.
    Existing OS environment variables take priority over .env values.
    """
    target = env_path or (PROJECT_ROOT / ".env")
    loaded: dict[str, str] = {}

    if not target.exists():
        return loaded

    for raw_line in target.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue

        key, value = line.split("=", 1)
        key = key.strip()
        # Strip optional surrounding single or double quotes from values.
        value = value.strip().strip('"').strip("'")
        loaded[key] = value
        os.environ.setdefault(key, value)

    return loaded


def setup_logging(
    name: str = "sales_pipeline",
    log_file: str = "pipeline.log",
    level: str | None = None,
) -> logging.Logger:
    """Configure a logger that writes to both the console and logs/<log_file>."""
    ensure_runtime_directories()
    load_env_file()

    level_name = (level or os.getenv("LOG_LEVEL", "INFO")).upper()
    numeric_level = getattr(logging, level_name, logging.INFO)

    logger = logging.getLogger(name)
    logger.setLevel(numeric_level)

    # Avoid attaching duplicate handlers if setup_logging() is called multiple times.
    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        fmt="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    console_handler = logging.StreamHandler()
    console_handler.setLevel(numeric_level)
    console_handler.setFormatter(formatter)

    file_handler = logging.FileHandler(LOGS_DIR / log_file, encoding="utf-8")
    file_handler.setLevel(numeric_level)
    file_handler.setFormatter(formatter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)
    logger.propagate = False
    return logger
