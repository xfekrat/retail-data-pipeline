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
           WHEN nullif(btrim(invoice), '') IS NULL
             OR nullif(btrim(stock_code), '') IS NULL
             OR quantity IS NULL OR price IS NULL OR invoice_date IS NULL THEN 'missing_value'
           -- CASE stops at the first match, so later casts only see valid text.
           WHEN quantity !~ '^-?\d{1,9}$'
             OR price !~ '^-?\d{1,8}(\.\d+)?$'
             OR invoice_date !~ '^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}(\.\d+)?$'
             OR customer_id !~ '^\d{1,9}(\.0)?$'
             -- Right shape, impossible value (month 13): reject the row, not the run.
             OR NOT pg_input_is_valid(invoice_date, 'timestamp') THEN 'unparseable_value'
           WHEN upper(btrim(stock_code)) LIKE 'TEST%' THEN 'test_record'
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

ALTER TABLE staging.sales
    ADD PRIMARY KEY (source_sheet, source_row),
    ALTER COLUMN invoice SET NOT NULL,
    ALTER COLUMN stock_code SET NOT NULL,
    ALTER COLUMN quantity SET NOT NULL,
    ALTER COLUMN invoiced_at SET NOT NULL,
    ALTER COLUMN unit_price SET NOT NULL;

CREATE TABLE staging.rejected AS
SELECT source_sheet, source_row, reason
FROM classified
WHERE reason IS NOT NULL;

ALTER TABLE staging.rejected ADD PRIMARY KEY (source_sheet, source_row);
