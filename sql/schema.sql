-- Star Schema DDL for the End-to-End Sales Data Engineering Pipeline
-- Target RDBMS: MySQL Community Edition 8.0

-- Dimension: Product
-- One canonical row per normalized uppercase StockCode.
CREATE TABLE IF NOT EXISTS dim_product (
    product_key INT AUTO_INCREMENT PRIMARY KEY,
    stock_code VARCHAR(32) NOT NULL,
    product_description VARCHAR(255) NOT NULL,
    item_category VARCHAR(32) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_dim_product_stock_code UNIQUE (stock_code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Dimension: Customer
-- Registered customers carry numeric string IDs; missing IDs map to 'GUEST'.
CREATE TABLE IF NOT EXISTS dim_customer (
    customer_key INT AUTO_INCREMENT PRIMARY KEY,
    customer_id VARCHAR(20) NOT NULL,
    is_registered_customer TINYINT(1) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
    CONSTRAINT uq_dim_customer_id UNIQUE (customer_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Dimension: Date
-- Calendar grain (YYYYMMDD integer key) supporting fast time-series rollups.
CREATE TABLE IF NOT EXISTS dim_date (
    date_key INT PRIMARY KEY,
    full_date DATE NOT NULL,
    year_num SMALLINT NOT NULL,
    quarter_num TINYINT NOT NULL,
    month_num TINYINT NOT NULL,
    month_name VARCHAR(15) NOT NULL,
    day_num TINYINT NOT NULL,
    day_of_week VARCHAR(15) NOT NULL,
    is_weekend TINYINT(1) NOT NULL,
    CONSTRAINT uq_dim_date_full_date UNIQUE (full_date)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Dimension: Country
-- Customer/invoice geography as reported in the retail transaction log.
CREATE TABLE IF NOT EXISTS dim_country (
    country_key INT AUTO_INCREMENT PRIMARY KEY,
    country_name VARCHAR(100) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_dim_country_name UNIQUE (country_name)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Operational Audit Table
-- Tracks every ETL execution run, record reconciliation counts, and failures.
CREATE TABLE IF NOT EXISTS pipeline_audit (
    run_id VARCHAR(36) PRIMARY KEY,
    started_at DATETIME NOT NULL,
    completed_at DATETIME NULL,
    source_file VARCHAR(500) NOT NULL,
    extracted_count INT NOT NULL DEFAULT 0,
    accepted_count INT NOT NULL DEFAULT 0,
    rejected_count INT NOT NULL DEFAULT 0,
    loaded_fact_count INT NOT NULL DEFAULT 0,
    status VARCHAR(20) NOT NULL,
    error_message TEXT NULL
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;

-- Fact Table: Sales Transaction Lines
-- Grain: one unique transaction line from an invoice or cancellation.
-- Idempotency is enforced via uq_fact_transaction_line_id (deterministic SHA-256).
CREATE TABLE IF NOT EXISTS fact_sales (
    sales_fact_key BIGINT AUTO_INCREMENT PRIMARY KEY,
    transaction_line_id CHAR(64) NOT NULL,
    invoice_no VARCHAR(20) NOT NULL,
    product_key INT NOT NULL,
    customer_key INT NOT NULL,
    date_key INT NOT NULL,
    country_key INT NOT NULL,
    run_id VARCHAR(36) NOT NULL,
    invoice_timestamp DATETIME NOT NULL,
    transaction_type VARCHAR(20) NOT NULL,
    is_cancellation TINYINT(1) NOT NULL,
    quantity INT NOT NULL,
    unit_price DECIMAL(12, 4) NOT NULL,
    line_revenue DECIMAL(14, 4) NOT NULL,
    abs_line_amount DECIMAL(14, 4) NOT NULL,
    line_description VARCHAR(255) NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    CONSTRAINT uq_fact_transaction_line_id UNIQUE (transaction_line_id),
    CONSTRAINT fk_fact_product FOREIGN KEY (product_key) REFERENCES dim_product (product_key),
    CONSTRAINT fk_fact_customer FOREIGN KEY (customer_key) REFERENCES dim_customer (customer_key),
    CONSTRAINT fk_fact_date FOREIGN KEY (date_key) REFERENCES dim_date (date_key),
    CONSTRAINT fk_fact_country FOREIGN KEY (country_key) REFERENCES dim_country (country_key),
    CONSTRAINT fk_fact_audit FOREIGN KEY (run_id) REFERENCES pipeline_audit (run_id),
    INDEX idx_fact_invoice_no (invoice_no),
    INDEX idx_fact_date_key (date_key),
    INDEX idx_fact_product_key (product_key),
    INDEX idx_fact_customer_key (customer_key),
    INDEX idx_fact_country_key (country_key),
    INDEX idx_fact_tx_type (transaction_type),
    INDEX idx_fact_run_id (run_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_0900_ai_ci;
