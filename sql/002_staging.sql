CREATE SCHEMA IF NOT EXISTS staging;

DROP TABLE IF EXISTS staging.sales, staging.rejected;

-- A line that appears in both sheets (they overlap in December 2010) is kept once.
-- Matching on the copy number keeps repeated lines inside one sheet.
CREATE TEMPORARY TABLE classified ON COMMIT DROP AS
WITH numbered AS (
    SELECT *,
           row_number() OVER (
               PARTITION BY source_sheet, invoice, stock_code, description,
                            quantity, invoice_date, price, customer_id, country
               ORDER BY source_row) AS copy
    FROM raw.online_retail
), matched AS (
    SELECT *,
           min(source_sheet) OVER (
               PARTITION BY invoice, stock_code, description, quantity,
                            invoice_date, price, customer_id, country, copy) AS first_sheet
    FROM numbered
)
SELECT *,
       CASE
           WHEN source_sheet > first_sheet THEN 'overlap_between_sheets'
           WHEN invoice LIKE 'A%' THEN 'accounting_adjustment'
           WHEN price::numeric <= 0 THEN 'non_positive_price'
           WHEN (invoice LIKE 'C%' AND quantity::integer >= 0)
             OR (invoice NOT LIKE 'C%' AND quantity::integer <= 0) THEN 'quantity_sign_mismatch'
       END AS reason
FROM matched;

CREATE TABLE staging.sales AS
SELECT source_sheet,
       source_row,
       invoice,
       stock_code,
       description,
       quantity::integer                                   AS quantity,
       invoice_date::timestamp                             AS invoiced_at,
       price::numeric(12, 3)                               AS unit_price,
       (quantity::integer * price::numeric(12, 3))         AS amount,
       coalesce(customer_id::numeric::integer, 0)          AS customer_id,  -- 0 = unknown
       country,
       invoice LIKE 'C%'                                   AS is_cancellation
FROM classified
WHERE reason IS NULL;

ALTER TABLE staging.sales ADD PRIMARY KEY (source_sheet, source_row);

CREATE TABLE staging.rejected AS
SELECT source_sheet, source_row, reason
FROM classified
WHERE reason IS NOT NULL;

ALTER TABLE staging.rejected ADD PRIMARY KEY (source_sheet, source_row);
