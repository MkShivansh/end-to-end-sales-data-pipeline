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

> **Note:** Exact column types, nullability constraints, indexes, and the deterministic line-key strategy will be finalized after inspecting the actual UCI dataset in Phase 2.

---

## 5. Security & Configuration Architecture

- Database credentials and runtime settings are stored in a local `.env` file (excluded from Git via `.gitignore`).
- `.env.example` documents required environment variables safely without real secrets.
- Virtual environments (`.venv/`), caches (`__pycache__/`), logs (`logs/`), and large datasets are excluded from version control.

---

## 6. Architecture Change Log

- **Phase 1:** Initialized baseline ETL architecture, repository configuration, security boundaries (`.gitignore`, `.env.example`), and documentation structure.
