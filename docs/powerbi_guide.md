# Power BI Desktop Dashboard Guide (Phase 7)

This guide explains how to connect **Power BI Desktop** to the MySQL `sales_dw` Star Schema, define the DAX measures, build the 5 required report pages, and verify that every visual matches the verified SQL metrics in `sql/analytics.sql`.

---

## 1. Prerequisites

1. Install **Power BI Desktop** (free from Microsoft Store or Microsoft Download Center).
2. Install **MySQL Connector/NET** (required by Power BI Desktop to connect to MySQL Server).
3. Ensure MySQL `8.0` (`MySQL80` service) is running and `sales_dw` has been populated via:
   ```powershell
   .\.venv\Scripts\python.exe -m src.pipeline
   ```

---

## 2. Connect Power BI Desktop to MySQL

**Quick Open (Recommended):** Open `dashboard/sales_dw.pbids` directly in Power BI Desktop (`PBIDesktopStore.exe dashboard\sales_dw.pbids`). It pre-configures `localhost:3306` / `sales_dw` in `Import` mode and prompts only for your MySQL `Database` username and password.

**Manual Steps:**
1. Open **Power BI Desktop** -> **Get data** -> **More...** -> **Database** -> **MySQL database**.
2. Enter:
   - **Server:** `localhost` (or `localhost:3306`)
   - **Database:** `sales_dw`
3. Authenticate with your local MySQL user and password (`Database` credentials).
4. In the Navigator, select these **5 Star Schema tables** (recommended over flat views so Power BI's columnar engine handles slicing natively):
   - `fact_sales`
   - `dim_product`
   - `dim_customer`
   - `dim_date`
   - `dim_country`
5. Click **Load** (Import mode gives the fastest interactive filtering on 534,128 rows).

---

## 3. Verify Star Schema Relationships (Model View)

Ensure single-direction **1-to-Many (`1 -> *`)** relationships from dimensions to `fact_sales`:

- `dim_product[product_key]` -> `fact_sales[product_key]`
- `dim_customer[customer_key]` -> `fact_sales[customer_key]`
- `dim_date[date_key]` -> `fact_sales[date_key]`
- `dim_country[country_key]` -> `fact_sales[country_key]`

Mark `dim_date` as a **Date Table** using `dim_date[full_date]` (`dim_date` contains `374` contiguous daily rows from `2010-12-01` through `2011-12-09` with zero date gaps, including non-trading Saturdays and holidays). Do not relate `dim_date[full_date]` directly to `fact_sales[invoice_timestamp]`—use the integer `date_key` (`1 -> *`, single-direction filter from `dim_date` to `fact_sales`).

---

## 4. Create DAX Measures

Create a dedicated `_Measures` table (or place these measures on `fact_sales`):

```dax
Gross Sales Revenue =
CALCULATE(
    SUM(fact_sales[line_revenue]),
    fact_sales[transaction_type] = "SALE"
)

Cancellation Impact =
CALCULATE(
    SUM(fact_sales[line_revenue]),
    fact_sales[transaction_type] = "CANCELLATION"
)

Net Revenue =
SUM(fact_sales[line_revenue])

Total Sale Orders =
CALCULATE(
    DISTINCTCOUNT(fact_sales[invoice_no]),
    fact_sales[transaction_type] = "SALE"
)

Total Cancellation Orders =
CALCULATE(
    DISTINCTCOUNT(fact_sales[invoice_no]),
    fact_sales[transaction_type] = "CANCELLATION"
)

Net Units Sold =
SUM(fact_sales[quantity])

Average Order Value =
DIVIDE([Gross Sales Revenue], [Total Sale Orders], 0)

Cancellation Rate % =
DIVIDE(ABS([Cancellation Impact]), [Gross Sales Revenue], 0)
```

> **Note on AOV agreement with SQL:** In `sql/analytics.sql` Query 1, `AVG(invoice_revenue)` over `SALE` invoices equals `10,631,048.74 / 19,959 = 532.64`. Using `DIVIDE([Gross Sales Revenue], [Total Sale Orders], 0)` reproduces `532.64` identically!

---

## 5. Required Dashboard Pages & Visuals

Build these 5 report tabs and add shared slicers (`dim_date[year_num]`, `dim_date[month_name]`, `dim_country[country_name]`, `dim_product[item_category]`, `dim_customer[is_registered_customer]`):

1. **Sales Overview**
   - KPI Cards: `Net Revenue`, `Gross Sales Revenue`, `Total Sale Orders`, `Average Order Value`, `Net Units Sold`
   - Line/Area Chart: `Net Revenue` by `dim_date[year_num]` & `dim_date[month_name]`
   - Bar Chart: `Net Revenue` by `dim_country[country_name]` (Top 10)
2. **Product Performance**
   - Horizontal Bar Charts: Top 10 Products by `Net Revenue` and Top 10 Products by `Net Units Sold` (filter `dim_product[item_category] = "MERCHANDISE"`)
   - Matrix/Table: `stock_code`, `product_description`, `Net Units Sold`, `Gross Sales Revenue`, `Net Revenue`
3. **Customer Analysis**
   - Donut Chart: `Net Revenue` split by `dim_customer[is_registered_customer]` (`Registered` vs `Guest`)
   - Bar/Table Visual: Top 15 Registered Customers (`customer_id != "GUEST"`) by `Net Revenue`, `Total Sale Orders`, `Average Order Value`
4. **Geographic Sales Analysis**
   - Filled Map / Shape Map: `Net Revenue` by `dim_country[country_name]`
   - Table: Country, `Total Sale Orders`, `Net Units Sold`, `Net Revenue`, `% Share of Net Revenue`
5. **Sales Trends and Returns**
   - Combo Line & Clustered Column Chart: Monthly `Gross Sales Revenue`, `Cancellation Impact`, and `Cancellation Rate %`
   - Bar Chart: Top 10 Most Cancelled Products (`ABS([Cancellation Impact])` filtered to `MERCHANDISE`)

---

## 6. SQL-to-Power-BI Reconciliation Checklist

Before saving to `dashboard/sales_dashboard.pbix`, confirm your unfiltered visuals match these verified MySQL `sales_dw` benchmarks:

| Metric | Verified MySQL Value |
| :--- | ---: |
| **Gross Sales Revenue** | `10,631,048.74` |
| **Cancellation Impact** | `-893,979.73` |
| **Net Revenue** | `9,737,069.01` |
| **Total Sale Orders** | `19,959` |
| **Total Cancellation Orders** | `3,836` |
| **Net Units Sold** | `5,296,859` |
| **Average Order Value (AOV)** | `532.64` |
| **UK Net Revenue (84.00%)** | `8,178,190.24` |
| **Registered Customer Share** | `85.02%` (`8,278,519.42`) |
| **Guest Checkout Share** | `14.98%` (`1,458,549.59`) |

Save the finished Power BI file as `dashboard/sales_dashboard.pbix` and optionally export screenshots to `docs/screenshots/`.
