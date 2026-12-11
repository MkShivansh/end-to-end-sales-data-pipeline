# Pipeline Architecture

## 1. Overview

This project implements a **modular batch ETL (Extract, Transform, Load) pipeline** for an online retail business using Python, Pandas, NumPy, MySQL 8.0, SQL, and Power BI Desktop.

The design prioritizes:
- **Immutability of raw data:** Source files in `data/raw/` are never edited in place.
- **Auditability:** Problematic records are routed to `data/rejected/` with clear reasons rather than silently dropped, and every pipeline execution is logged in `pipeline_audit`.
- **Modularity:** Extraction, transformation, validation, and database loading live in independent modules so each can be tested and maintained separately.
- **Idempotency:** Re-running the pipeline on the same dataset will not create duplicate business records in MySQL.

---

## 2. End-to-End Data Flow

```mermaid
flowchart LR
    A["Raw Dataset<br/>(data/raw/)"] --> B["Extract<br/>(src/ingestion/extract.py)"]
    B --> C["Transform & Clean<br/>(src/transformation/transform.py)"]
    C --> D["Validate<br/>(src/validation/validate.py)"]
    D -->|Valid Records| E["Processed Output<br/>(data/processed/)"]
    D -->|Invalid Records| F["Rejected Output<br/>(data/rejected/)"]
    E --> G["Load to MySQL<br/>(src/database/load.py)"]
    G --> H["MySQL Star Schema<br/>(fact_sales, dims, pipeline_audit)"]
    H --> I["SQL Analytics<br/>(sql/analytics.sql)"]
    H --> J["Power BI Dashboard<br/>(dashboard/)"]
```

---

## 3. Target Data Zones

| Zone | Path | Purpose | Tracked in Git? |
| :--- | :--- | :--- | :--- |
| **Raw** | `data/raw/` | Unmodified original UCI Online Retail dataset | No (ignored) |
| **Processed** | `data/processed/` | Cleaned, standardized, validated datasets ready for loading | No (ignored) |
| **Rejected** | `data/rejected/` | Records failing cleaning/validation rules with rejection reason metadata | No (ignored) |

---

## 4. Target Analytical Database Design (Star Schema)

The analytical layer in MySQL 8.0 will follow a **Star Schema** centered on transaction-line facts:

- **`fact_sales`**: Transaction-line grain measures (quantity, unit price, line revenue, transaction classification) and foreign keys to dimensions, plus a deterministic unique line identifier to prevent duplicate loads.
- **`dim_product`**: Product attributes (`StockCode`, standardized `Description`).
- **`dim_customer`**: Customer attributes (`CustomerID`, including handling for missing/guest customers).
- **`dim_date`**: Calendar attributes derived from `InvoiceDate` (date, year, quarter, month, day, day of week).
- **`dim_country`**: Geographic dimension (`Country`).
- **`pipeline_audit`**: Operational metadata for each ETL run (run ID, timestamps, extracted/accepted/rejected counts, status, error details).

> **Note (Updated in Phase 2 after dataset inspection):**
> - **Deterministic Transaction-Line Key:** Source inspection showed `5,268` exact duplicate rows across all 8 columns, and `10,615` post-dedup rows sharing `(InvoiceNo, StockCode)` with different quantities/prices or descriptions. After rejecting exact duplicates, every remaining row is uniquely identified by hashing all 8 normalized source attributes (`InvoiceNo`, `StockCode`, `Description`, `Quantity`, `InvoiceDate`, `UnitPrice`, `CustomerID`, `Country`) using SHA-256—guaranteed deterministic and independent of row order.
> - **Guest Customers:** `135,080` rows lack `CustomerID` (mostly valid POS/guest sales), so `dim_customer` will include a sentinel `'UNKNOWN'` / `'GUEST'` member rather than dropping ~25% of valid sales revenue.
> - **Cancellations vs. Inventory Write-offs:** Only `C`-prefixed invoices (`9,288` rows) represent customer cancellations/returns; `1,336` non-`C` rows with `Quantity <= 0` and `UnitPrice == 0` are warehouse write-offs/adjustments and will be routed to `data/rejected/`.

---

## 5. Security & Configuration Architecture

- Database credentials and runtime settings are stored in a local `.env` file (excluded from Git via `.gitignore`).
- `.env.example` documents required environment variables safely without real secrets.
- Virtual environments (`.venv/`), caches (`__pycache__/`), logs (`logs/`), and large datasets are excluded from version control.

---

## 6. Architecture Change Log

- **Phase 1:** Initialized baseline ETL architecture, repository configuration, security boundaries (`.gitignore`, `.env.example`), and documentation structure.
- **Phase 2:** Added `src/config.py` and `src/ingestion/extract.py` to ingest `data/raw/Online Retail.xlsx` (`541,909` rows, `8` columns) non-destructively with schema verification and `logs/extraction_stats.json` auditing; finalized grain & anomaly rules from raw profiling.
- **Phase 3:** Added `src/transformation/transform.py` separating `534,128` accepted rows (`524,877` sales, `9,251` cancellations) from `7,781` rejected rows (`5,268` exact duplicates, `1,336` non-cancellation write-offs, `1,174` invalid prices, `3` accounting adjustments) with deterministic SHA-256 `transaction_line_id` keys and `logs/transformation_stats.json`.
- **Phase 4:** Added `src/validation/validate.py` enforcing 9 quality-gate checks (schema, types, nulls, unique line keys, quantity/price invariants, timestamps, revenue arithmetic, dimension integrity, and raw-to-output row reconciliation) and generating `logs/validation_report.json`.
- **Phase 5 (Schema & Loader Implemented):** Added `sql/schema.sql`, `sql/validation_queries.sql`, `src/database/connection.py`, `src/database/load.py`, `src/pipeline.py`, and unit tests (`tests/test_database.py`) for idempotent MySQL loading and `pipeline_audit` tracking.
- **Phase 5 (Live Verification Complete):** Connected to MySQL 8.0.45 (`sales_dw`), loaded `534,128` `fact_sales` rows (`3,827` products, `4,372` customers, `305` dates, `38` countries), verified `0` orphaned FKs and exact revenue reconciliation (`9,737,069.01` net), and confirmed `0` duplicate inserts on rerun via `pipeline_audit`.
- **Phase 6:** Created and verified 10 analytical queries in `sql/analytics.sql` against `sales_dw` covering KPIs, seasonality, country share, product leaderboards, customer segmentation, and cancellation rates.
- **Phase 7 & 8:** Added Power BI views (`sql/powerbi_views.sql`, verified against `sales_dw`), step-by-step Power BI build & DAX reconciliation guide (`docs/powerbi_guide.md`), end-to-end integration tests (`tests/test_pipeline_e2e.py`), finalized `README.md`, and interview Q&A in `docs/PROJECT_EXPLANATION.md`.
- **Calendar Dimension Fix:** Updated `_upsert_dimensions()` in `src/database/load.py` to populate a continuous daily calendar (`374` gap-free rows from `2010-12-01` to `2011-12-09`) in `dim_date` using `pd.date_range(..., freq="D")` so Power BI can mark `dim_date[full_date]` as a Date Table without altering any `fact_sales` rows or SQL metrics.
- **Phase 7 (Completed):** Built, reconciled, and verified `dashboard/sales_dashboard.pbix` in Power BI Desktop (`2.160.1233.0`) connected to `sales_dw` with all 5 Star Schema tables, continuous `dim_date` marked as Date Table, 8 DAX measures, synced dropdown slicers across all 5 report pages, and chronological trend sorting.
