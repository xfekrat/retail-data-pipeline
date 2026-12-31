-- Before/after plans for the two queries in docs/performance.md.
--   docker compose exec -T db psql -U retail -d retail < sql/benchmark.sql
DROP INDEX IF EXISTS mart.fact_sales_customer_id_invoiced_at_idx,
                     mart.fact_sales_date_stock_code_amount_gbp_idx;
VACUUM ANALYZE mart.fact_sales;

\echo '=== before'
EXPLAIN (ANALYZE, BUFFERS)
SELECT invoice, stock_code, quantity, amount_gbp
FROM mart.fact_sales WHERE customer_id = 13085 ORDER BY invoiced_at;

EXPLAIN (ANALYZE, BUFFERS)
SELECT stock_code, sum(amount_gbp) FROM mart.fact_sales
WHERE date BETWEEN '2011-11-01' AND '2011-11-07'
GROUP BY 1 ORDER BY 2 DESC LIMIT 10;

CREATE INDEX fact_sales_customer_id_invoiced_at_idx
    ON mart.fact_sales (customer_id, invoiced_at);
CREATE INDEX fact_sales_date_stock_code_amount_gbp_idx
    ON mart.fact_sales (date) INCLUDE (stock_code, amount_gbp);
-- An index-only scan needs an up-to-date visibility map.
VACUUM ANALYZE mart.fact_sales;

\echo '=== after'
EXPLAIN (ANALYZE, BUFFERS)
SELECT invoice, stock_code, quantity, amount_gbp
FROM mart.fact_sales WHERE customer_id = 13085 ORDER BY invoiced_at;

EXPLAIN (ANALYZE, BUFFERS)
SELECT stock_code, sum(amount_gbp) FROM mart.fact_sales
WHERE date BETWEEN '2011-11-01' AND '2011-11-07'
GROUP BY 1 ORDER BY 2 DESC LIMIT 10;
