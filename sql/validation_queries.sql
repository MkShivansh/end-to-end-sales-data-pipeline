-- Post-Load Database Validation Queries
-- Purpose: Verify record counts, referential integrity, idempotency,
-- and financial totals after loading data into MySQL.

-- 1. Check row counts across all Star Schema and audit tables
SELECT 'dim_product' AS table_name, COUNT(*) AS row_count FROM dim_product
UNION ALL
SELECT 'dim_customer', COUNT(*) FROM dim_customer
UNION ALL
SELECT 'dim_date', COUNT(*) FROM dim_date
UNION ALL
SELECT 'dim_country', COUNT(*) FROM dim_country
UNION ALL
SELECT 'fact_sales', COUNT(*) FROM fact_sales
UNION ALL
SELECT 'pipeline_audit', COUNT(*) FROM pipeline_audit;

-- 2. Verify zero duplicate deterministic transaction_line_id keys in fact_sales
SELECT
    COUNT(*) AS total_rows,
    COUNT(DISTINCT transaction_line_id) AS distinct_line_ids,
    COUNT(*) - COUNT(DISTINCT transaction_line_id) AS duplicate_line_ids
FROM fact_sales;

-- 3. Verify referential integrity (no orphaned foreign keys)
SELECT
    SUM(CASE WHEN p.product_key IS NULL THEN 1 ELSE 0 END) AS missing_products,
    SUM(CASE WHEN c.customer_key IS NULL THEN 1 ELSE 0 END) AS missing_customers,
    SUM(CASE WHEN d.date_key IS NULL THEN 1 ELSE 0 END) AS missing_dates,
    SUM(CASE WHEN g.country_key IS NULL THEN 1 ELSE 0 END) AS missing_countries
FROM fact_sales f
LEFT JOIN dim_product p ON f.product_key = p.product_key
LEFT JOIN dim_customer c ON f.customer_key = c.customer_key
LEFT JOIN dim_date d ON f.date_key = d.date_key
LEFT JOIN dim_country g ON f.country_key = g.country_key;

-- 4. Verify revenue reconciliation against transformation summary
SELECT
    COUNT(*) AS total_fact_lines,
    SUM(CASE WHEN transaction_type = 'SALE' THEN 1 ELSE 0 END) AS sale_lines,
    SUM(CASE WHEN transaction_type = 'CANCELLATION' THEN 1 ELSE 0 END) AS cancellation_lines,
    ROUND(SUM(CASE WHEN transaction_type = 'SALE' THEN line_revenue ELSE 0 END), 2) AS gross_sales_revenue,
    ROUND(SUM(CASE WHEN transaction_type = 'CANCELLATION' THEN line_revenue ELSE 0 END), 2) AS cancellation_impact,
    ROUND(SUM(line_revenue), 2) AS net_revenue
FROM fact_sales;

-- 5. Inspect recent pipeline execution audit logs
SELECT
    run_id,
    started_at,
    completed_at,
    extracted_count,
    accepted_count,
    rejected_count,
    loaded_fact_count,
    status,
    error_message
FROM pipeline_audit
ORDER BY started_at DESC
LIMIT 10;
