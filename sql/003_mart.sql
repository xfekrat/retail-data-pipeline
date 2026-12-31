CREATE SCHEMA IF NOT EXISTS mart;

DROP TABLE IF EXISTS mart.fact_sales, mart.dim_date, mart.dim_customer, mart.dim_product;

-- One row per calendar day, with the latest rate published on or before it.
CREATE TABLE mart.dim_date AS
SELECT day::date                          AS date,
       extract(year FROM day)::integer    AS year,
       extract(month FROM day)::integer   AS month,
       extract(isodow FROM day)::integer  AS weekday,
       fx.rate_date,
       fx.gbp_usd
FROM (SELECT generate_series(min(invoiced_at)::date, max(invoiced_at)::date, '1 day') AS day
      FROM staging.sales) days
LEFT JOIN LATERAL (
    SELECT rate_date, gbp_usd
    FROM raw.exchange_rate
    WHERE rate_date <= days.day::date AND rate_date >= days.day::date - 5
    ORDER BY rate_date DESC
    LIMIT 1) fx ON true;
ALTER TABLE mart.dim_date ADD PRIMARY KEY (date);

-- A customer who moved keeps the country of the latest sale.
CREATE TABLE mart.dim_customer AS
SELECT DISTINCT ON (customer_id)
       customer_id,
       CASE WHEN customer_id = 0 THEN 'Unknown' ELSE country END AS country
FROM staging.sales
ORDER BY customer_id, invoiced_at DESC, source_row DESC;
ALTER TABLE mart.dim_customer ADD PRIMARY KEY (customer_id);

-- Codes that differ only in case or spaces are one product,
-- named by its most frequent description.
CREATE TABLE mart.dim_product AS
SELECT code AS stock_code,
       mode() WITHIN GROUP (ORDER BY description) AS description,
       -- An explicit list: some codes without digits are real products.
       CASE
           WHEN code IN ('POST', 'DOT', 'C2') THEN 'shipping'
           WHEN code IN ('AMAZONFEE', 'BANK CHARGES', 'CRUK') THEN 'fee'
           WHEN code IN ('M', 'D', 'S', 'ADJUST', 'ADJUST2') THEN 'adjustment'
           WHEN code LIKE 'GIFT\_%' THEN 'gift_voucher'
           ELSE 'product'
       END AS line_type
FROM (SELECT upper(btrim(stock_code)) AS code, description FROM staging.sales) lines
GROUP BY code;
ALTER TABLE mart.dim_product ADD PRIMARY KEY (stock_code);

CREATE TABLE mart.fact_sales AS
SELECT s.source_sheet,
       s.source_row,
       s.invoice,
       s.invoiced_at,
       d.date,
       s.customer_id,
       upper(btrim(s.stock_code))               AS stock_code,
       s.country,
       s.quantity,
       s.unit_price                             AS unit_price_gbp,
       s.amount                                 AS amount_gbp,
       round(s.amount * d.gbp_usd, 4)           AS amount_usd,
       s.is_cancellation
FROM staging.sales s
JOIN mart.dim_date d ON d.date = s.invoiced_at::date;

ALTER TABLE mart.fact_sales
    ADD PRIMARY KEY (source_sheet, source_row),
    ADD FOREIGN KEY (date) REFERENCES mart.dim_date,
    ADD FOREIGN KEY (customer_id) REFERENCES mart.dim_customer,
    ADD FOREIGN KEY (stock_code) REFERENCES mart.dim_product;

-- Lookups by customer and by date range; see docs/performance.md.
CREATE INDEX ON mart.fact_sales (customer_id, invoiced_at);
CREATE INDEX ON mart.fact_sales (date) INCLUDE (stock_code, amount_gbp);

ANALYZE mart.fact_sales;
