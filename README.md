# End-to-End Sales Data Engineering Pipeline

A portfolio Data Engineering project implementing an incremental, modular batch ETL pipeline for the **UCI Online Retail Dataset** (~541,909 transaction lines), transforming raw retail transactions into a validated **MySQL Star Schema** for SQL analytics and **Power BI** reporting.

---

## Business Objective

Online retail transaction logs often contain missing customer IDs, duplicate entries, cancelled invoices, returns, invalid prices, and inconsistent product descriptions. This pipeline:

1. Extracts raw transactional data without modifying the source file.
2. Cleans, standardizes, and classifies sales, returns, and cancellations.
3. Separates accepted records from rejected records with explicit rejection reasons.
4. Validates data quality before loading.
5. Loads data idempotently into a MySQL Star Schema (`fact_sales`, dimensions, and `pipeline_audit`).
6. Supports business analytics in SQL and interactive reporting in Power BI Desktop.

---

## Tech Stack

- **Language:** Python 3.14
- **Data Processing:** Pandas, NumPy
- **Database:** MySQL Community Edition 8.0
- **Analytics & BI:** SQL, Power BI Desktop
- **Version Control:** Git & GitHub

---

## Target Architecture

```text
Raw Dataset (data/raw/)
        |
        v
Data Extraction (src/ingestion/extract.py)
        |
        v
Cleaning & Transformation (src/transformation/transform.py)
        |
        v
Data Validation (src/validation/validate.py)
   |                    |
   v                    v
Accepted             Rejected (data/rejected/)
   |
   v
MySQL Star Schema (src/database/load.py)
   |
   +--> SQL Analytics (sql/analytics.sql)
   +--> Power BI Dashboard (dashboard/sales_dashboard.pbix)
```

For full architectural details, see [docs/architecture.md](docs/architecture.md). For beginner-friendly explanations of every component and interview talking points, see [docs/PROJECT_EXPLANATION.md](docs/PROJECT_EXPLANATION.md).

---

## Local Setup (Phase 1)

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

### 4. Configure environment variables

Copy `.env.example` to `.env` and update the MySQL credentials for your local server:

```powershell
Copy-Item .env.example .env
```

---

## Development Status

- [x] Phase 1: Environment and Project Setup
- [x] Phase 2: Dataset Exploration and Ingestion
- [x] Phase 3: Data Cleaning and Transformation
- [ ] Phase 4: Data Validation
- [ ] Phase 5: MySQL Database Integration
- [ ] Phase 6: SQL Analytics
- [ ] Phase 7: Power BI Dashboard
- [ ] Phase 8: Final Testing and Documentation
