# End-to-End Sales Data Engineering Pipeline

A portfolio Data Engineering project implementing a modular, tested, idempotent batch ETL pipeline for the **UCI Online Retail Dataset** (`541,909` transaction lines), transforming raw retail transactions into a validated **MySQL 8.0 Star Schema** (`sales_dw`) for SQL analytics and Power BI reporting.

---

## Business Objective

Raw online retail transaction logs contain duplicate rows, missing customer identifiers, cancelled invoices, zero-price warehouse write-offs, accounting adjustments, and inconsistent product descriptions. This pipeline:

1. Ingests raw data non-destructively from `data/raw/` while validating the source schema.
2. Cleans, standardizes, and classifies `SALE` vs. `CANCELLATION` lines and `MERCHANDISE` vs. `SERVICE_OR_FEE` items.
3. Routes anomalous and duplicate records to `data/rejected/` with explicit `rejection_reason` codes (zero silent drops).
4. Enforces a 9-check quality gate before database loading.
5. Loads records idempotently into a MySQL 8.0 Star Schema (`fact_sales`, `dim_product`, `dim_customer`, `dim_date`, `dim_country`, and `pipeline_audit`).
6. Provides SQL analytics (`sql/analytics.sql`) and Power BI views/DAX guidance (`docs/powerbi_guide.md`).

---

## Tech Stack

- **Language:** Python 3.14
- **Data Processing:** Pandas (`3.1.2`), NumPy (`2.5.5`), OpenPyXL (`3.1.5`)
- **Database:** MySQL Community Edition `8.0.45` (`mysql-connector-python 26.10.0`)
- **Analytics & BI:** SQL, Power BI Desktop
- **Testing & VCS:** `unittest`, Git & GitHub

---

## Architecture & Project Structure

```text
Raw Dataset (data/raw/Online Retail.xlsx)
        |
        v
Data Extraction (src/ingestion/extract.py)
        |
        v
Cleaning & Transformation (src/transformation/transform.py)
        |
        v
Data Validation Gate (src/validation/validate.py)
   |                    |
   v                    v
Accepted (534,128)   Rejected (7,781 -> data/rejected/)
   |
   v
MySQL Star Schema (src/database/load.py -> sales_dw)
   |
   +--> SQL Validation & Analytics (sql/validation_queries.sql, sql/analytics.sql)
   +--> Power BI Views & Dashboard Guide (sql/powerbi_views.sql, docs/powerbi_guide.md)
```

For full design details, see [docs/architecture.md](docs/architecture.md).  
For beginner-friendly module explanations and interview Q&A, see [docs/PROJECT_EXPLANATION.md](docs/PROJECT_EXPLANATION.md).

---

## Verified Pipeline Metrics (UCI Online Retail Dataset)

| Stage / Metric | Verified Result |
| :--- | ---: |
| **Extracted Raw Rows** | `541,909` |
| **Accepted Analytical Rows** | `534,128` (`524,877` sales + `9,251` cancellations) |
| **Rejected Rows (Quarantined)** | `7,781` (`5,268` exact duplicates, `1,336` write-offs, `1,174` invalid prices, `3` bad-debt adjustments) |
| **Gross Sales Revenue** | `10,631,048.74` |
| **Cancellation Impact** | `-893,979.73` |
| **Net Revenue** | `9,737,069.01` |
| **Total Sale Orders / AOV** | `19,959` orders / `532.64` AOV |
| **Star Schema Counts** | `fact_sales`: `534,128` · `dim_product`: `3,827` · `dim_customer`: `4,372` · `dim_date`: `374` *(continuous calendar)* · `dim_country`: `38` |
| **Idempotency Rerun Test** | `0` new rows inserted on second execution (`fact_sales` stayed `534,128`) |

---

## Setup & Execution Instructions

### 1. Clone and enter the repository

```powershell
git clone <your-repo-url>
cd end-to-end-sales-data-pipeline
```

### 2. Create and activate the Python virtual environment

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
```

### 3. Install dependencies

```powershell
pip install -r requirements.txt
```

### 4. Place the official dataset in `data/raw/`

Download the UCI Online Retail dataset from https://archive.ics.uci.edu/dataset/352/online+retail and place `Online Retail.xlsx` inside `data/raw/`.

### 5. Configure local MySQL credentials

Copy `.env.example` to `.env` and set your MySQL 8.0 credentials:

```powershell
Copy-Item .env.example .env
```

### 6. Run the full ETL pipeline

```powershell
.\.venv\Scripts\python.exe -m src.pipeline
```

Optional dry-run without writing to MySQL:

```powershell
.\.venv\Scripts\python.exe -m src.pipeline --skip-db
```

### 7. Run automated tests

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
```

### 8. Power BI Desktop Integration

Open [dashboard/sales_dashboard.pbix](dashboard/sales_dashboard.pbix) in **Power BI Desktop** (connected via Import mode to MySQL `sales_dw` using [dashboard/sales_dw.pbids](dashboard/sales_dw.pbids) and [dashboard/dax_measures.dax](dashboard/dax_measures.dax)). The 5 report pages (`Sales Overview`, `Product Performance`, `Customer Analysis`, `Geographic Sales Analysis`, `Sales Trends and Returns`) are reconciled to the MySQL benchmarks above. See [docs/powerbi_guide.md](docs/powerbi_guide.md) for the full schema, DAX, and visual specification.

---

## Power BI Dashboard Screenshots

### 1. Sales Overview
![Sales Overview](docs/screenshots/Sales%20Overview.png)

### 2. Product Performance
![Product Performance](docs/screenshots/Product%20Performance.png)

### 3. Customer Analysis
![Customer Analysis](docs/screenshots/Customer%20Analysis.png)

### 4. Geographic Sales Analysis
![Geographic Sales Analysis](docs/screenshots/Geographic%20Sales%20Analysis.png)

### 5. Sales Trends and Returns
![Sales Trends and Returns](docs/screenshots/Sales%20Trends%20and%20Returns.png)

---

## Development Status

- [x] Phase 1: Environment and Project Setup
- [x] Phase 2: Dataset Exploration and Ingestion
- [x] Phase 3: Data Cleaning and Transformation
- [x] Phase 4: Data Validation
- [x] Phase 5: MySQL Database Integration
- [x] Phase 6: SQL Analytics
- [x] Phase 7: Power BI Dashboard (`dashboard/sales_dashboard.pbix` completed & reconciled)
- [x] Phase 8: Final Testing and Documentation
