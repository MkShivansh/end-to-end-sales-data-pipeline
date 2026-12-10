-- =============================================================================
-- Power BI Helper Views (MySQL 8.0)
-- Database: sales_dw
-- Purpose: Provide pre-validated analytical views alongside the Star Schema
--          tables so Power BI visuals can be reconciled directly against SQL.
-- =============================================================================

CREATE OR REPLACE VIEW vw_kpi_summary AS
WITH invoice_totals AS (
    SELECT
        f.invoice_no,
        f.transaction_type,
        SUM(f.quantity) AS invoice_units,
        SUM(f.line_revenue) AS invoice_revenue
    FROM fact_sales f
    GROUP BY f.invoice_no, f.transaction_type
)
SELECT
    COUNT(DISTINCT CASE WHEN transaction_type = 'SALE' THEN invoice_no END) AS total_sale_orders,
    COUNT(DISTINCT CASE WHEN transaction_type = 'CANCELLATION' THEN invoice_no END) AS total_cancellation_orders,
    SUM(CASE WHEN transaction_type = 'SALE' THEN invoice_units ELSE 0 END) AS gross_units_sold,
    SUM(CASE WHEN transaction_type = 'CANCELLATION' THEN ABS(invoice_units) ELSE 0 END) AS cancelled_units,
    SUM(invoice_units) AS net_units_sold,
    ROUND(SUM(CASE WHEN transaction_type = 'SALE' THEN invoice_revenue ELSE 0 END), 2) AS gross_sales_revenue,
    ROUND(SUM(CASE WHEN transaction_type = 'CANCELLATION' THEN invoice_revenue ELSE 0 END), 2) AS cancellation_impact,
    ROUND(SUM(invoice_revenue), 2) AS net_revenue,
    ROUND(AVG(CASE WHEN transaction_type = 'SALE' THEN invoice_revenue END), 2) AS average_order_value
FROM invoice_totals;

CREATE OR REPLACE VIEW vw_monthly_sales_trends AS
SELECT
    d.year_num,
    d.month_num,
    d.month_name,
    CONCAT(d.year_num, '-', LPAD(d.month_num, 2, '0')) AS year_month_label,
    COUNT(DISTINCT CASE WHEN f.transaction_type = 'SALE' THEN f.invoice_no END) AS sale_orders,
    COUNT(DISTINCT CASE WHEN f.transaction_type = 'CANCELLATION' THEN f.invoice_no END) AS cancellation_orders,
    SUM(CASE WHEN f.transaction_type = 'SALE' THEN f.quantity ELSE 0 END) AS gross_units,
    SUM(f.quantity) AS net_units,
    ROUND(SUM(CASE WHEN f.transaction_type = 'SALE' THEN f.line_revenue ELSE 0 END), 2) AS gross_sales_revenue,
    ROUND(SUM(CASE WHEN f.transaction_type = 'CANCELLATION' THEN f.line_revenue ELSE 0 END), 2) AS cancellation_impact,
    ROUND(SUM(f.line_revenue), 2) AS net_revenue
FROM fact_sales f
JOIN dim_date d ON f.date_key = d.date_key
GROUP BY d.year_num, d.month_num, d.month_name;
