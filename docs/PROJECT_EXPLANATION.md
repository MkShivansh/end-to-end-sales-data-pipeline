# Project Explanation & Learning Guide

This document explains every part of the **End-to-End Sales Data Engineering Pipeline** in plain, beginner-friendly language. It is updated after each development phase so you can understand not just *what* was built, but *why* each engineering decision was made and how to explain it in an interview.

---

## Phase 1: Environment and Project Setup

### 1.1 Virtual Environment (`.venv/`) and `requirements.txt`

1. **WHAT was implemented?**
   - An isolated Python 3.14 virtual environment (`.venv/`) and a pinned dependency list in `requirements.txt` (`pandas==3.1.2`, `numpy==2.5.5`).
2. **WHY was it necessary?**
   - Different Python projects often need different library versions. Installing packages globally can break other projects or produce "it works on my machine" errors. Pinning exact versions in `requirements.txt` ensures another engineer (or interviewer) can recreate the exact same setup.
3. **HOW does it work?**
   - `.venv/` holds a self-contained copy of Python and `pip`. When activated, any `python` or `pip` command uses `.venv/` instead of the system-wide Python. `pip install -r requirements.txt` reads the exact package versions and installs them.
4. **HOW does it interact with other components?**
   - Every Python script we build in later phases (`extract.py`, `transform.py`, `validate.py`, `load.py`, `pipeline.py`) and every automated test will run inside `.venv/`.
5. **What happens when something goes wrong?**
   - If you run `python` without activating `.venv/`, you may get `ModuleNotFoundError: No module named 'pandas'` because global Python does not have the project's libraries. Solution: activate `.venv` or invoke `.venv\Scripts\python.exe` directly.
6. **What Data Engineering concept does it demonstrate?**
   - **Reproducible environments & dependency management** — essential for moving pipelines reliably from a laptop to a staging or production server.
7. **How can you explain it in an interview?**
   > "I isolated project dependencies in a Python virtual environment and pinned exact library versions in `requirements.txt` so the pipeline produces consistent results across machines."

---

### 1.2 Git Ignore Rules (`.gitignore`)

1. **WHAT was implemented?**
   - A `.gitignore` file at the repository root excluding `.venv/`, `.env`, `__pycache__/`, `logs/`, `data/raw/`, `data/processed/`, `data/rejected/`, and editor/OS temporary files.
2. **WHY was it necessary?**
   - Three critical reasons:
     1. **Security:** `.env` holds database passwords; committing it leaks credentials.
     2. **Repository size & cleanliness:** `.venv/` and raw/processed datasets (~541,909 rows) are large and regenerated or downloaded externally, not source code.
     3. **Noise reduction:** `__pycache__/`, `.pytest_cache/`, and `.log` files change on every run and clutter Git history.
3. **HOW does it work?**
   - Before staging or committing files, Git checks `.gitignore` patterns and skips matching files and directories. Notice the rule `!.env.example`—the `!` overrides `.env.*` so the safe template *is* committed while the real `.env` is ignored.
4. **HOW does it interact with other components?**
   - Protects future phases: when Phase 2 downloads the UCI dataset into `data/raw/` and Phase 5 creates `.env` with MySQL credentials, Git will automatically keep them out of commits.
5. **What happens when something goes wrong?**
   - If a file was already committed *before* adding it to `.gitignore`, Git keeps tracking it until you explicitly untrack it with `git rm --cached <file>`. That is why we configure `.gitignore` in Phase 1 before our very first commit.
6. **What Data Engineering concept does it demonstrate?**
   - **Source-code vs. artifact/secret separation** — separating versioned pipeline code from runtime data, secrets, and build artifacts.
7. **How can you explain it in an interview?**
   > "I configured `.gitignore` before the initial commit so secrets like `.env`, virtual environments, runtime logs, and large data files never enter Git history, while keeping `.env.example` tracked for onboarding."

---

### 1.3 Environment Template (`.env.example`)

1. **WHAT was implemented?**
   - A template configuration file `.env.example` listing `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, `MYSQL_PASSWORD`, and `LOG_LEVEL` with placeholder values.
2. **WHY was it necessary?**
   - Hardcoding database passwords inside Python scripts is a major security risk and makes it awkward to run the same code against different databases (local vs. test). A template tells teammates exactly which variables must be defined without exposing real credentials.
3. **HOW does it work?**
   - A developer copies `.env.example` to `.env` locally and enters their real MySQL credentials. Later in Phase 5, Python will read these variables from the environment at runtime.
4. **HOW does it interact with other components?**
   - `src/config.py` and `src/database/connection.py` (built in later phases) will rely on these environment variables to connect to MySQL.
5. **What happens when something goes wrong?**
   - If someone clones the repository and forgets to create `.env` (or misses a variable like `MYSQL_PASSWORD`), the pipeline should fail fast with a clear configuration error rather than silently hanging or using unsafe defaults.
6. **What Data Engineering concept does it demonstrate?**
   - **Twelve-Factor App configuration** — storing environment-specific config and secrets in environment variables rather than source code.
7. **How can you explain it in an interview?**
   > "I avoided hardcoding database credentials by defining a `.env.example` contract and keeping actual secrets in an untracked `.env` file loaded at runtime."

---

### 1.4 Documentation Baseline (`README.md`, `docs/architecture.md`, `docs/PROJECT_EXPLANATION.md`)

1. **WHAT was implemented?**
   - `README.md` for quick onboarding, `docs/architecture.md` for system design and data flow, and this living `docs/PROJECT_EXPLANATION.md`.
2. **WHY was it necessary?**
   - A pipeline that only works in the author's head is hard to maintain, review, or demonstrate to hiring managers. Documentation built incrementally stays accurate to what is actually implemented.
3. **HOW does it work?**
   - Each phase updates these documents alongside code changes so the architecture diagram, setup instructions, and code explanations stay in sync.
4. **What Data Engineering concept does it demonstrate?**
   - **Engineering maintainability and data lineage documentation** — making pipeline assumptions and data movement transparent.
5. **How can you explain it in an interview?**
   > "I maintained living architecture and engineering docs alongside the code, documenting every cleaning rule, schema choice, and trade-off as each phase was built."

---

## Phase 2: Dataset Exploration and Ingestion

### 2.1 Why `openpyxl` Was Added (`requirements.txt`)

1. **WHAT was implemented?**
   - Added `openpyxl==3.1.5` to `requirements.txt` and installed it inside `.venv`.
2. **WHY was it necessary?**
   - The official UCI Online Retail archive (`online_retail.zip`) distributes the raw dataset as an Excel workbook (`Online Retail.xlsx`), not a CSV file. Pandas requires an Excel reader engine (`openpyxl`) to parse `.xlsx` files.
3. **HOW does it work?**
   - `src/ingestion/extract.py` passes `engine="openpyxl"` to `pd.read_excel(...)` for `.xlsx` files, while still supporting `.csv` files for flexibility and lightweight test fixtures.
4. **How can you explain it in an interview?**
   > "Because the official UCI dataset ships as `.xlsx`, I added `openpyxl` as the Pandas Excel engine and kept `Online Retail.xlsx` untouched in `data/raw/` to preserve raw data immutability."

---

### 2.2 Key Findings from Exploring the Raw Dataset (`541,909` rows, `8` columns)

Before writing cleaning logic, we profiled the real dataset and discovered several critical data quality patterns:

- **Schema & Size:** `541,909` rows across `InvoiceNo`, `StockCode`, `Description`, `Quantity`, `InvoiceDate` (`2010-12-01` to `2011-12-09`), `UnitPrice`, `CustomerID`, and `Country` (`38` distinct values, including `Unspecified`).
- **Missing Values:**
  - `CustomerID` is missing in `135,080` rows (~24.9%), and non-null IDs appear as floats (`17850.0`) because Pandas/Excel represents integer columns containing `NaN` as `float64`.
  - `Description` is missing in `1,454` rows—all `1,454` belong to zero-price or non-cancellation negative-quantity rows; valid positive-price sales (`530,104` rows) and `C`-prefixed cancellations (`9,288` rows) have `0` missing descriptions.
- **Exact Duplicates:** `5,268` extra exact duplicate rows exist across all 8 columns (`10,147` rows total involved). However, `10,615` post-deduplication rows legitimately share `(InvoiceNo, StockCode)` with different quantities (e.g., two separate scans on the same invoice).
- **Why Negative Quantities Are NOT All Returns (`10,624` rows):**
  - `9,288` rows have `InvoiceNo` starting with `C` and `Quantity < 0` with `UnitPrice > 0` — these are **cancelled orders / customer returns**.
  - `1,336` rows have `Quantity <= 0` *without* a `C` prefix, and **all 1,336 have `UnitPrice == 0.0`**, missing `CustomerID`, and warehouse notes like `?`, `damages`, `faulty`, `mouldy, thrown away.`, `check`, or `Given away` — these are **inventory write-offs / operational adjustments**, not customer returns!
- **Accounting Adjustments (`3` rows):** Invoices `A563185`, `A563186`, and `A563187` use `StockCode = "B"` (`"Adjust bad debt"`) with `UnitPrice = ±11062.06`.
- **Zero-Price Positive-Quantity Rows (`1,179` rows):** Rows with `Quantity > 0` and `UnitPrice == 0.0` (mostly missing `CustomerID` and/or `Description`), representing zero-revenue manual entries/samples rather than billed sales.
- **Product Description Drift:** `113,452` rows have leading/trailing whitespace in `Description`, and `647` `StockCode`s map to more than one stripped description (e.g., `"BUNTING , SPOTTY"` vs `"SPOTTY BUNTING"`).

---

### 2.3 Central Configuration & Logging (`src/config.py`)

1. **WHAT was implemented?**
   - Centralized path constants (`PROJECT_ROOT`, `RAW_DATA_DIR`, `PROCESSED_DATA_DIR`, `REJECTED_DATA_DIR`, `LOGS_DIR`), a built-in `.env` file parser (`load_env_file`), and a dual console+file logger (`setup_logging`).
2. **WHY was it necessary?**
   - Hardcoding relative paths like `"data/raw/..."` breaks when a script or test is launched from a different directory. Using `Path(__file__).resolve().parent.parent` ensures paths always resolve reliably from the repository root.
3. **HOW does it interact with other components?**
   - Every module (`extract.py`, and upcoming `transform.py`, `validate.py`, `load.py`, `pipeline.py`) imports paths and `setup_logging()` from `src/config.py`.
4. **What happens when something goes wrong?**
   - `ensure_runtime_directories()` automatically creates `data/` subdirectories and `logs/` if missing so file logging never crashes on a fresh clone.

---

### 2.4 Raw Data Extraction (`src/ingestion/extract.py`)

1. **WHAT was implemented?**
   - `extract_raw_data()` reads `.xlsx` or `.csv` files, forces `InvoiceNo`, `StockCode`, and `Country` to `string` dtype, checks that all 8 expected columns exist, computes `ExtractionStats` (row count, null counts, exact duplicate count, date range, duration), and optionally saves `logs/extraction_stats.json`.
2. **WHY was it necessary?**
   - If Pandas guesses types automatically, numeric-looking `StockCode`s with leading zeros or mixed alphanumeric formats can be corrupted into numbers, and missing columns would cause confusing `KeyError` crashes later during transformation instead of failing fast at ingestion.
3. **HOW does it work?**
   - `_read_source_file()` dispatches based on file extension (`.xlsx` via `openpyxl`, `.csv` via `pd.read_csv`).
   - `_validate_raw_schema()` verifies `EXPECTED_RAW_COLUMNS` are all present.
   - `_compute_stats()` records row/null/duplicate/date metrics without altering the DataFrame or touching the file on disk.
4. **What happens when something goes wrong?**
   - Missing input files raise `FileNotFoundError`; missing columns or unsupported extensions raise `ValueError` and log the error immediately.
5. **What Data Engineering concept does it demonstrate?**
   - **Schema-on-read validation & non-destructive ingestion** — verifying source contract integrity and capturing lineage metrics at the entry boundary without mutating source data.
6. **How can you explain it in an interview?**
   > "My ingestion module reads the raw Excel/CSV dataset with explicit string types on identifiers so codes aren't corrupted, validates required columns upfront to fail fast, and records row, null, duplicate, and date-range metrics into `extraction_stats.json` for auditability."

---

## Phase 3: Data Cleaning and Transformation

### 3.1 Cleaning Rules and Business Justifications (`src/transformation/transform.py`)

1. **WHAT was implemented?**
   - Modular cleaning functions that separate exact duplicates, standardize types and text, classify transactions (`SALE` vs `CANCELLATION`), separate anomalous records with explicit `rejection_reason` codes, unify product descriptions per `StockCode`, compute revenue and calendar features, and generate deterministic SHA-256 `transaction_line_id` keys.
2. **WHY was each rule necessary?**
   - **Exact Duplicates (`5,268` rows rejected as `EXACT_DUPLICATE_ROW`):** Detected across all 8 raw columns *before* description normalization so genuine same-invoice lines with different quantities or descriptions are never lost.
   - **Uppercase `StockCode` & `InvoiceNo` Normalization:** Profiling revealed `112` case-only `StockCode` collisions (such as `15056bl` and `15056BL` for the same product). Normalizing to uppercase prevents split product rows and avoids `Duplicate entry` failures in MySQL's default case-insensitive collation.
   - **Guest Customer Handling (`132,564` rows mapped to `GUEST`):** Dropping rows without `CustomerID` would erase ~25% of legitimate revenue. Instead, we retain them with `customer_id = "GUEST"` and `is_registered_customer = False`.
   - **Separating Write-offs from Returns:** `1,336` rows with `Quantity <= 0` and no `C` invoice prefix all had `UnitPrice = 0` and warehouse notes (`damages`, `faulty`, `?`), so they are rejected as `NON_CANCELLATION_NON_POSITIVE_QUANTITY` rather than counted as customer returns. Only `C`-prefixed invoices (`9,251` surviving rows) are classified as `CANCELLATION`.
   - **4-Decimal Price & Revenue Precision:** Four valid rows (`PADS` and `BANK CHARGES`) have `UnitPrice = 0.001`. Rounding to 4 decimals preserves exact line math instead of truncating `0.001` to `0.00`.
   - **Service/Fee Flagging (`item_category`):** Non-merchandise codes (`POST`, `DOT`, `M`, `D`, `C2`, `S`, `BANK CHARGES`, `AMAZONFEE`, `CRUK`, `PADS`, `B`) are flagged as `SERVICE_OR_FEE` (`2,892` rows) instead of `MERCHANDISE` (`531,236` rows) so analysts can inspect both total billed revenue and merchandise-only revenue.
3. **HOW does it work?**
   - `transform_sales_data()` runs in sequence:
     1. `identify_and_separate_duplicates()`
     2. `standardize_types_and_formats()`
     3. `classify_and_filter_records()`
     4. `standardize_product_descriptions()` (picks most frequent cleaned description per `StockCode`, breaking ties alphabetically)
     5. `derive_metrics_and_keys()` (calculates `line_revenue = Quantity * UnitPrice`, calendar columns, and SHA-256 `transaction_line_id`)
   - Running on the full `541,909` raw rows produced `534,128` accepted rows (`524,877` sales + `9,251` cancellations) and `7,781` rejected rows (`534,128 + 7,781 = 541,909`), with gross sales revenue `10,631,048.74`, cancellation impact `-893,979.73`, and net revenue `9,737,069.01`.
4. **HOW does it interact with other components?**
   - Consumes the raw DataFrame from `extract.py`, writes `data/processed/cleaned_sales.csv`, `data/rejected/rejected_sales.csv`, and `logs/transformation_stats.json`, and hands the accepted DataFrame to `validate.py` (Phase 4).
5. **What happens when something goes wrong?**
   - Invalid rows are never silently deleted—every excluded row lands in `data/rejected/rejected_sales.csv` with its `rejection_reason`.
6. **What Data Engineering concept does it demonstrate?**
   - **Deterministic surrogate/natural line hashing, dead-letter/quarantine routing (`data/rejected/`), and non-destructive schema standardization.**
7. **How can you explain it in an interview?**
   > "Rather than blindly dropping rows with missing `CustomerID` or negative quantities, I profiled the raw data first. I kept guest sales under a `'GUEST'` sentinel, separated `1,336` zero-price warehouse write-offs from real `C`-prefixed cancellations, preserved 4-decimal pricing for `0.001` items, routed `7,781` anomalous/duplicate rows to `data/rejected/` with explicit reason codes, and generated deterministic SHA-256 line IDs so reruns stay idempotent."

---

## Phase 4: Data Validation

### 4.1 Quality-Gate Checks (`src/validation/validate.py`)

1. **WHAT was implemented?**
   - Nine automated validation checks (`check_required_columns`, `check_expected_data_types`, `check_null_constraints`, `check_duplicate_transaction_lines`, `check_valid_quantities`, `check_valid_prices`, `check_valid_transaction_dates`, `check_revenue_calculation`, and `check_referential_integrity`) plus `validate_sales_data()` which writes `logs/validation_report.json`.
2. **WHY was it necessary?**
   - Cleaning logic can silently regress or encounter unexpected source data in future batches. A dedicated quality gate acts like a circuit breaker: if any invariant breaks (for example, duplicate `transaction_line_id`s or `line_revenue != quantity * unit_price`), the pipeline stops *before* loading bad data into MySQL.
3. **HOW does it work?**
   - Each check inspects the transformed DataFrame independently and returns a `ValidationCheckResult(check_name, passed, failed_rows, details)`.
   - `check_referential_integrity()` also verifies that every `stock_code` maps to exactly one canonical `product_description` (preventing duplicate rows in `dim_product`) and checks `accepted + rejected == expected_input_rows`.
   - With `strict=True`, `validate_sales_data()` raises `DataValidationError` if any check fails.
   - All `9/9` checks passed across all `534,128` processed rows.
4. **HOW does it interact with other components?**
   - Sits directly between `transform_sales_data()` (Phase 3) and `load_to_mysql()` (Phase 5), orchestrated by `pipeline.py`.
5. **What happens when something goes wrong?**
   - Failed checks are logged in detail, saved to `logs/validation_report.json`, and halt database loading cleanly via `DataValidationError`.
6. **What Data Engineering concept does it demonstrate?**
   - **Data quality gates / Write-Audit-Publish pattern** — validating invariants and reconciliation totals before publishing records into the analytical warehouse.
7. **How can you explain it in an interview?**
   > "I built a 9-point quality gate between transformation and database loading that checks schema, nullability, unique line IDs, quantity/price rules, revenue math, 1-to-1 product description mapping, and raw-to-output row reconciliation—halting the pipeline before any invalid batch touches MySQL."

---

## Phase 5: MySQL Database Integration

### 5.1 Star Schema Design (`sql/schema.sql`)

1. **WHAT was implemented?**
   - A MySQL 8.0 Star Schema with 4 dimension tables (`dim_product`, `dim_customer`, `dim_date`, `dim_country`), 1 transaction-line fact table (`fact_sales`), and 1 operational audit table (`pipeline_audit`).
2. **WHY was a Star Schema chosen?**
   - Analytical queries (Power BI visuals and SQL KPIs) slice numeric measures (`quantity`, `line_revenue`, `abs_line_amount`) by descriptive attributes (product, customer, date, country). A Star Schema minimizes join hops (one join from fact to each dimension), avoids repeating product/country strings across half a million fact rows, and enforces clean foreign-key integrity.
3. **HOW does the deterministic grain work?**
   - `fact_sales` uses a `BIGINT AUTO_INCREMENT` surrogate `sales_fact_key` plus a `UNIQUE (transaction_line_id)` `CHAR(64)` SHA-256 hash built from the normalized line attributes. Because the UCI dataset has no native line ID—and multiple lines in the same invoice can share `(InvoiceNo, StockCode)`—this deterministic hash prevents duplicate inserts on pipeline reruns without relying on arbitrary row numbers.
4. **How can you explain it in an interview?**
   > "I modeled the warehouse as a Star Schema at the transaction-line grain, using `DECIMAL(12,4)`/`DECIMAL(14,4)` for exact monetary math, surrogate integer keys for fast joins, and a `UNIQUE` SHA-256 `transaction_line_id` so rerunning the ETL never creates duplicate business rows."

---

### 5.2 Connection Management & Idempotent Loader (`src/database/connection.py`, `src/database/load.py`, `src/pipeline.py`)

1. **WHAT was implemented?**
   - `MySQLConfig` reads `MYSQL_HOST`, `MYSQL_PORT`, `MYSQL_DATABASE`, `MYSQL_USER`, and `MYSQL_PASSWORD` from `.env` (rejecting missing or placeholder credentials).
   - `load_to_mysql()` initializes the schema if needed, records a `RUNNING` entry in `pipeline_audit`, upserts all 4 dimensions via `ON DUPLICATE KEY UPDATE`, maps surrogate keys in Python, batch-inserts `fact_sales` in 5,000-row chunks using `ON DUPLICATE KEY UPDATE transaction_line_id = transaction_line_id`, and updates `pipeline_audit` to `SUCCESS` (or `FAILED` on rollback).
   - `src/pipeline.py` orchestrates Extract -> Transform -> Validate -> Load from a single CLI entrypoint (`python -m src.pipeline`).
2. **WHY was it implemented this way?**
   - **Idempotency:** Rerunning the pipeline updates dimension attributes safely and leaves existing `fact_sales` lines untouched (`loaded_fact_count = 0`).
   - **Transactional safety with durable failure audits:** Because the initial `RUNNING` row is committed before the data transaction begins, if `fact_sales` fails mid-load, the data changes roll back cleanly while a separate session still marks `pipeline_audit.status = 'FAILED'` with the error message.
3. **What Data Engineering concept does it demonstrate?**
   - **Idempotent batch loading, upsert dimensions, surrogate key resolution, and transactional audit logging.**
4. **How can you explain it in an interview?**
   > "My loader upserts dimensions first, resolves surrogate keys in memory, and batch-inserts facts in 5,000-row chunks inside a single transaction with `ON DUPLICATE KEY UPDATE` idempotency. If a load fails, all partial writes roll back while `pipeline_audit` still records the `FAILED` status and error details."

### 5.3 Live MySQL Verification & Idempotency Results

- **Run 1 (`run_id=a0da0d1f-4936-46dc-bd16-d0d5d208b11e`):** Loaded `534,128` new rows into `fact_sales`, `3,827` rows in `dim_product`, `4,372` in `dim_customer`, `305` in `dim_date`, and `38` in `dim_country`.
- **Run 2 (`run_id=58a8d281-d5da-46e3-ad9e-51f5eb5e9409`):** Re-executed `python -m src.pipeline` on the exact same dataset—`0` new rows inserted, `fact_sales` remained at `534,128` rows with `0` duplicates and `0` orphaned foreign keys.
- **Financial Reconciliation (`sql/validation_queries.sql`):** `gross_sales_revenue = 10,631,048.74`, `cancellation_impact = -893,979.73`, `net_revenue = 9,737,069.01`—matching the Python transformation summary to the cent.
- **Run 3 (`run_id=3a1e385b-b36d-4ad4-94f7-ea3cad083e46` — Continuous Calendar Fix):** Updated `_upsert_dimensions()` in `src/database/load.py` to generate a continuous daily calendar (`pd.date_range(min_date, max_date, freq="D")`), expanding `dim_date` from `305` trading days to `374` gap-free calendar days (`2010-12-01` to `2011-12-09`) so Power BI accepts `dim_date[full_date]` as a Date Table. Re-running the pipeline inserted `0` new rows into `fact_sales`, and all SQL analytics remained identical.

---

## Phase 6: SQL Analytics

### 6.1 Business Analytics Suite (`sql/analytics.sql`)

1. **WHAT was implemented?**
   - Ten analytical queries executed directly against `sales_dw` covering KPIs (revenue, orders, units, AOV), merchandise vs. service/fee breakdown, monthly trends with MoM growth and running totals, country market share, top-selling & top-revenue products, registered vs. guest customer split, above-average customer spenders, and monthly/product cancellation analysis.
2. **WHY are CTEs, Subqueries, and Window Functions used?**
   - **CTEs (`WITH invoice_totals AS ...`):** Invoice-level metrics like **Average Order Value (AOV = 532.64)** cannot be averaged directly from `fact_sales` rows, because an order has many line items. A CTE first aggregates `fact_sales` to one row per invoice, then computes `AVG(invoice_revenue)`.
   - **Window Functions (`LAG`, `SUM() OVER`, `RANK`, `DENSE_RANK`):** Unlike `GROUP BY` which collapses rows, window functions calculate across related rows *without* collapsing them—letting us display each month's net revenue alongside the previous month (`LAG`), Month-over-Month `%` growth, and cumulative revenue (`SUM() OVER (ORDER BY year_num, month_num)`), as well as each country's `%` of total revenue (`SUM() OVER ()`).
   - **Subqueries in `HAVING`:** Query 8 compares each registered customer's spend against the dynamic average registered-customer spend computed by a nested subquery.
3. **Key Observed Results from `sales_dw`:**
   - **Executive KPIs:** `19,959` sale orders, `3,836` cancellation orders, `5,572,419` gross units, `275,560` cancelled units, `5,296,859` net units, `10,631,048.74` gross sales, `-893,979.73` cancellations, `9,737,069.01` net revenue, `532.64` AOV.
   - **Top Country:** `United Kingdom` (`8,178,190.24`, `84.00%` share), followed by `Netherlands` (`2.92%`), `EIRE` (`2.70%`), `Germany` (`2.28%`), and `France` (`2.03%`).
   - **Top Products:** Most units sold: `22197 POPCORN HOLDER` (`56,427` net units); highest revenue: `22423 REGENCY CAKESTAND 3 TIER` (`164,459.49`).
   - **Customer Segments:** `4,371` registered customers generated `85.02%` (`8,278,519.42`) of net revenue; `Guest Checkout` generated `14.98%` (`1,458,549.59`).
   - **Peak & Returns:** Highest net revenue month was November 2011 (`1,456,145.80`); December 2011 (`Dec 1–9` partial month) saw a `32.16%` cancellation rate driven largely by `23166 MEDIUM CERAMIC TOP STORAGE JAR` (`77,479.64` cancelled).
4. **How can you explain it in an interview?**
   > "I structured `sql/analytics.sql` around the Star Schema using CTEs to avoid grain traps when calculating Average Order Value, `LAG()` and cumulative `SUM() OVER` for monthly growth trends, `RANK()`/`DENSE_RANK()` for product leaderboards, and subqueries in `HAVING` to isolate high-value customers above average spend."

---

## Phase 7 & 8: Power BI Integration, Final Testing & Interview Preparation

### 7.1 Power BI Views & DAX Alignment (`sql/powerbi_views.sql`, `docs/powerbi_guide.md`)

1. **WHAT was implemented?**
   - Created and verified two MySQL views (`vw_kpi_summary` and `vw_monthly_sales_trends`) in `sales_dw` plus a complete Power BI Desktop connection, Star Schema relationship, DAX measure, and 5-page layout guide in `docs/powerbi_guide.md`.
2. **WHY was it implemented this way?**
   - Power BI Desktop connects directly to `sales_dw`'s 5 Star Schema tables (`fact_sales`, `dim_product`, `dim_customer`, `dim_date`, `dim_country`) in Import mode, while the verified SQL views and reconciliation table ensure every KPI card in Power BI agrees with `sql/analytics.sql` to the cent.
3. **Current status:**
   - **Completed and verified:** `dashboard/sales_dashboard.pbix` is built in Power BI Desktop (`2.160.1233.0`) using all 5 MySQL `sales_dw` tables (`dim_date` marked as Date Table with `374` continuous daily rows), all 8 DAX measures, synced dropdown slicers across all 5 report pages (`Sales Overview`, `Product Performance`, `Customer Analysis`, `Geographic Sales Analysis`, `Sales Trends and Returns`), chronological monthly sorting, and exact KPI reconciliation against MySQL (`9,737,069.01` net revenue, `19,959` sale orders, `532.64` AOV).

---

### 8.1 End-to-End Testing & Reproducibility (`tests/`)

- Every pipeline stage has automated `unittest` coverage:
  - `tests/test_extract.py`: schema validation, string code preservation, CSV/XLSX reading, stats.
  - `tests/test_transform.py`: duplicate separation, cleaning rules, 4-decimal pricing, deterministic SHA-256 IDs.
  - `tests/test_validate.py`: all 9 quality-gate checks and strict failure behavior.
  - `tests/test_database.py`: `.env` credential validation, idempotent load tracking, rollback + `FAILED` audit logging.
  - `tests/test_pipeline_e2e.py`: end-to-end orchestrator flow (`run_pipeline`) and SQL script presence checks.

---

### 8.2 Interview Questions & Answers (Grounded in This Implementation)

1. **What is ETL, and how did you structure yours?**
   > "ETL stands for Extract, Transform, Load. I separated each stage into its own Python module under `src/` (`extract.py`, `transform.py`, `validate.py`, `load.py`) orchestrated by `pipeline.py`, keeping raw files untouched in `data/raw/` and quarantining bad rows in `data/rejected/`."

2. **Why did you choose a Star Schema over a single flat table in MySQL?**
   > "Repeating product descriptions, customer flags, calendar attributes, and country names across `534,128` rows wastes storage and makes updates painful. Separating `dim_product` (`3,827` rows), `dim_customer` (`4,372` rows), `dim_date` (`374` continuous calendar rows), and `dim_country` (`38` rows) around `fact_sales` keeps joins fast using integer surrogate keys and simplifies Power BI slicing."

3. **How did you handle missing `CustomerID`s and negative quantities without distorting revenue?**
   > "Profiling showed `135,080` rows lacked `CustomerID`, representing `14.98%` of net revenue—so I mapped them to `'GUEST'` in `dim_customer` instead of dropping them. For negative quantities, I discovered `1,336` non-`C` rows all had `UnitPrice = 0` and warehouse notes like `damages` or `?`, so I rejected them as inventory write-offs while retaining `9,251` `C`-prefixed rows as `CANCELLATION`s."

4. **How do you guarantee idempotency if the pipeline is rerun?**
   > "The UCI dataset has no unique line ID, and `10,615` lines share `(InvoiceNo, StockCode)` with different quantities. After removing exact duplicates, I compute a deterministic SHA-256 `transaction_line_id` from all line attributes and enforce `UNIQUE (transaction_line_id)` in `fact_sales` with `ON DUPLICATE KEY UPDATE transaction_line_id = transaction_line_id`. On my second live run against MySQL, `0` new rows were inserted and total rows stayed `534,128`."

5. **How do you handle a failed database load?**
   > "Before starting the warehouse transaction, `load_to_mysql()` commits a `RUNNING` row in `pipeline_audit`. If loading dimensions or `fact_sales` fails, `conn.rollback()` reverts all partial writes cleanly, and a separate connection updates `pipeline_audit` to `FAILED` with the error message so the failure isn't lost in the rollback."

6. **What is the difference between `WHERE` and `HAVING`, and why did you use CTEs & Window Functions in SQL?**
   > "`WHERE` filters individual rows before grouping (e.g., `WHERE p.item_category = 'MERCHANDISE'`), while `HAVING` filters aggregated groups afterward (e.g., countries with `SUM(line_revenue) > 1000`). I used CTEs to aggregate line items to invoice grain before computing Average Order Value (`532.64`), and window functions like `LAG()` and `SUM() OVER` to compute month-over-month growth and cumulative revenue without collapsing monthly rows."







