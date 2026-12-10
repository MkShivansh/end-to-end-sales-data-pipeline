-- =============================================================================
-- Business Analytics SQL Suite (MySQL 8.0)
-- Database: sales_dw (Star Schema)
-- Demonstrates: SELECT/WHERE, GROUP BY/HAVING, JOINs, Subqueries, CTEs,
--               Window Functions, and Date-Based Aggregations.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Executive KPI Summary (Total Revenue, Orders, Units Sold, AOV)
-- Uses a CTE to calculate invoice-level totals first so Average Order Value (AOV)
-- measures revenue per completed order rather than per individual line item.
-- -----------------------------------------------------------------------------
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


-- -----------------------------------------------------------------------------
-- 2. Revenue Breakdown: Merchandise vs. Service/Fee Line Items
-- Demonstrates JOIN with dim_product and conditional aggregation.
-- -----------------------------------------------------------------------------
SELECT
    p.item_category,
    COUNT(*) AS line_count,
    SUM(f.quantity) AS net_units,
    ROUND(SUM(CASE WHEN f.transaction_type = 'SALE' THEN f.line_revenue ELSE 0 END), 2) AS gross_sales_revenue,
    ROUND(SUM(CASE WHEN f.transaction_type = 'CANCELLATION' THEN f.line_revenue ELSE 0 END), 2) AS cancellation_impact,
    ROUND(SUM(f.line_revenue), 2) AS net_revenue
FROM fact_sales f
JOIN dim_product p ON f.product_key = p.product_key
GROUP BY p.item_category
ORDER BY net_revenue DESC;


-- -----------------------------------------------------------------------------
-- 3. Monthly Revenue Trends with MoM Growth % and Running Cumulative Total
-- Demonstrates date-based aggregation (dim_date), CTEs, and Window Functions
-- (LAG for month-over-month comparison, SUM OVER for cumulative revenue).
-- -----------------------------------------------------------------------------
WITH monthly_metrics AS (
    SELECT
        d.year_num,
        d.month_num,
        d.month_name,
        COUNT(DISTINCT CASE WHEN f.transaction_type = 'SALE' THEN f.invoice_no END) AS sale_orders,
        SUM(CASE WHEN f.transaction_type = 'SALE' THEN f.quantity ELSE 0 END) AS gross_units,
        ROUND(SUM(CASE WHEN f.transaction_type = 'SALE' THEN f.line_revenue ELSE 0 END), 2) AS gross_sales_revenue,
        ROUND(SUM(CASE WHEN f.transaction_type = 'CANCELLATION' THEN f.line_revenue ELSE 0 END), 2) AS cancellation_impact,
        ROUND(SUM(f.line_revenue), 2) AS net_revenue
    FROM fact_sales f
    JOIN dim_date d ON f.date_key = d.date_key
    GROUP BY d.year_num, d.month_num, d.month_name
)
SELECT
    year_num,
    month_num,
    month_name,
    sale_orders,
    gross_units,
    gross_sales_revenue,
    cancellation_impact,
    net_revenue,
    LAG(net_revenue) OVER (ORDER BY year_num, month_num) AS prev_month_net_revenue,
    ROUND(
        (net_revenue - LAG(net_revenue) OVER (ORDER BY year_num, month_num))
        / NULLIF(LAG(net_revenue) OVER (ORDER BY year_num, month_num), 0) * 100,
        2
    ) AS mom_growth_pct,
    ROUND(SUM(net_revenue) OVER (ORDER BY year_num, month_num), 2) AS cumulative_net_revenue
FROM monthly_metrics
ORDER BY year_num, month_num;


-- -----------------------------------------------------------------------------
-- 4. Country-Wise Revenue Performance (with Market Share %)
-- Demonstrates JOIN with dim_country, GROUP BY + HAVING, and SUM() OVER ().
-- Filters countries with at least 100 net units or > 1,000 net revenue for signal.
-- -----------------------------------------------------------------------------
SELECT
    g.country_name,
    COUNT(DISTINCT CASE WHEN f.transaction_type = 'SALE' THEN f.invoice_no END) AS sale_orders,
    COUNT(DISTINCT c.customer_key) AS distinct_customers,
    SUM(f.quantity) AS net_units,
    ROUND(SUM(f.line_revenue), 2) AS net_revenue,
    ROUND(
        SUM(f.line_revenue) * 100.0 / SUM(SUM(f.line_revenue)) OVER (),
        2
    ) AS revenue_share_pct
FROM fact_sales f
JOIN dim_country g ON f.country_key = g.country_key
JOIN dim_customer c ON f.customer_key = c.customer_key
GROUP BY g.country_name
HAVING SUM(f.line_revenue) > 1000
ORDER BY net_revenue DESC
LIMIT 15;


-- -----------------------------------------------------------------------------
-- 5. Top 10 Best-Selling Merchandise Products by Units Sold
-- Excludes non-merchandise fees (POST, DOT, etc.) via WHERE clause and ranks
-- products using DENSE_RANK().
-- -----------------------------------------------------------------------------
WITH product_units AS (
    SELECT
        p.stock_code,
        p.product_description,
        SUM(CASE WHEN f.transaction_type = 'SALE' THEN f.quantity ELSE 0 END) AS gross_units_sold,
        SUM(f.quantity) AS net_units_sold,
        ROUND(SUM(f.line_revenue), 2) AS net_revenue
    FROM fact_sales f
    JOIN dim_product p ON f.product_key = p.product_key
    WHERE p.item_category = 'MERCHANDISE'
    GROUP BY p.stock_code, p.product_description
)
SELECT
    DENSE_RANK() OVER (ORDER BY net_units_sold DESC) AS unit_rank,
    stock_code,
    product_description,
    gross_units_sold,
    net_units_sold,
    net_revenue
FROM product_units
ORDER BY unit_rank, stock_code
LIMIT 10;


-- -----------------------------------------------------------------------------
-- 6. Top 10 Highest-Revenue Merchandise Products
-- Demonstrates RANK() window function over net revenue.
-- -----------------------------------------------------------------------------
WITH product_revenue AS (
    SELECT
        p.stock_code,
        p.product_description,
        COUNT(DISTINCT CASE WHEN f.transaction_type = 'SALE' THEN f.invoice_no END) AS order_count,
        SUM(f.quantity) AS net_units_sold,
        ROUND(SUM(f.line_revenue), 2) AS net_revenue,
        ROUND(AVG(f.unit_price), 2) AS avg_unit_price
    FROM fact_sales f
    JOIN dim_product p ON f.product_key = p.product_key
    WHERE p.item_category = 'MERCHANDISE'
    GROUP BY p.stock_code, p.product_description
)
SELECT
    RANK() OVER (ORDER BY net_revenue DESC) AS revenue_rank,
    stock_code,
    product_description,
    order_count,
    net_units_sold,
    avg_unit_price,
    net_revenue
FROM product_revenue
ORDER BY revenue_rank, stock_code
LIMIT 10;


-- -----------------------------------------------------------------------------
-- 7. Registered vs. Guest Customer Revenue Split
-- Shows why retaining guest checkouts in dim_customer is essential.
-- -----------------------------------------------------------------------------
SELECT
    CASE WHEN c.is_registered_customer = 1 THEN 'Registered Customer' ELSE 'Guest Checkout' END AS customer_segment,
    COUNT(DISTINCT c.customer_key) AS customer_count,
    COUNT(DISTINCT f.invoice_no) AS total_invoices,
    COUNT(*) AS line_items,
    ROUND(SUM(f.line_revenue), 2) AS net_revenue,
    ROUND(SUM(f.line_revenue) * 100.0 / SUM(SUM(f.line_revenue)) OVER (), 2) AS revenue_share_pct
FROM fact_sales f
JOIN dim_customer c ON f.customer_key = c.customer_key
GROUP BY c.is_registered_customer
ORDER BY net_revenue DESC;


-- -----------------------------------------------------------------------------
-- 8. Top Registered Customers Above Average Customer Spend (Subquery + CTE + Window)
-- Demonstrates a scalar subquery inside HAVING alongside CTE and NTILE ranking.
-- -----------------------------------------------------------------------------
WITH customer_summary AS (
    SELECT
        c.customer_id,
        COUNT(DISTINCT CASE WHEN f.transaction_type = 'SALE' THEN f.invoice_no END) AS sale_orders,
        COUNT(DISTINCT CASE WHEN f.transaction_type = 'CANCELLATION' THEN f.invoice_no END) AS cancel_orders,
        SUM(f.quantity) AS net_units,
        ROUND(SUM(f.line_revenue), 2) AS net_spend,
        MIN(d.full_date) AS first_purchase_date,
        MAX(d.full_date) AS last_purchase_date
    FROM fact_sales f
    JOIN dim_customer c ON f.customer_key = c.customer_key
    JOIN dim_date d ON f.date_key = d.date_key
    WHERE c.is_registered_customer = 1
    GROUP BY c.customer_id
    HAVING SUM(f.line_revenue) > (
        SELECT AVG(cust_rev)
        FROM (
            SELECT SUM(f2.line_revenue) AS cust_rev
            FROM fact_sales f2
            JOIN dim_customer c2 ON f2.customer_key = c2.customer_key
            WHERE c2.is_registered_customer = 1
            GROUP BY c2.customer_key
        ) AS registered_totals
    )
)
SELECT
    RANK() OVER (ORDER BY net_spend DESC) AS customer_rank,
    customer_id,
    sale_orders,
    cancel_orders,
    net_units,
    net_spend,
    ROUND(net_spend / NULLIF(sale_orders, 0), 2) AS avg_order_value,
    first_purchase_date,
    last_purchase_date
FROM customer_summary
ORDER BY customer_rank
LIMIT 15;


-- -----------------------------------------------------------------------------
-- 9. Return & Cancellation Analysis by Month
-- Tracks cancellation rate as a percentage of gross sales revenue.
-- -----------------------------------------------------------------------------
SELECT
    d.year_num,
    d.month_num,
    d.month_name,
    COUNT(DISTINCT CASE WHEN f.transaction_type = 'SALE' THEN f.invoice_no END) AS sale_orders,
    COUNT(DISTINCT CASE WHEN f.transaction_type = 'CANCELLATION' THEN f.invoice_no END) AS cancellation_orders,
    ROUND(SUM(CASE WHEN f.transaction_type = 'SALE' THEN f.line_revenue ELSE 0 END), 2) AS gross_sales_revenue,
    ROUND(ABS(SUM(CASE WHEN f.transaction_type = 'CANCELLATION' THEN f.line_revenue ELSE 0 END)), 2) AS cancelled_amount,
    ROUND(
        ABS(SUM(CASE WHEN f.transaction_type = 'CANCELLATION' THEN f.line_revenue ELSE 0 END))
        / NULLIF(SUM(CASE WHEN f.transaction_type = 'SALE' THEN f.line_revenue ELSE 0 END), 0) * 100,
        2
    ) AS cancellation_rate_pct
FROM fact_sales f
JOIN dim_date d ON f.date_key = d.date_key
GROUP BY d.year_num, d.month_num, d.month_name
ORDER BY d.year_num, d.month_num;


-- -----------------------------------------------------------------------------
-- 10. Top 10 Most Cancelled Merchandise Products (by Cancelled Amount)
-- Identifies products with the highest financial cancellation impact.
-- -----------------------------------------------------------------------------
SELECT
    p.stock_code,
    p.product_description,
    COUNT(*) AS cancellation_lines,
    SUM(ABS(f.quantity)) AS cancelled_units,
    ROUND(ABS(SUM(f.line_revenue)), 2) AS cancelled_amount
FROM fact_sales f
JOIN dim_product p ON f.product_key = p.product_key
WHERE f.transaction_type = 'CANCELLATION'
  AND p.item_category = 'MERCHANDISE'
GROUP BY p.stock_code, p.product_description
HAVING COUNT(*) >= 5
ORDER BY cancelled_amount DESC
LIMIT 10;
