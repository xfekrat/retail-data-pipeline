# Query performance

Measured with `EXPLAIN (ANALYZE, BUFFERS)` on PostgreSQL 16 in Docker, on `mart.fact_sales` (1,038,803 rows). Single local runs, so times vary between runs; buffer counts are the stable comparison.

Reproduce with:

```bash
docker compose exec -T db psql -U retail -d retail < sql/benchmark.sql
```

## 1. Sales history of one customer

```sql
SELECT invoice, stock_code, quantity, amount_gbp
FROM mart.fact_sales
WHERE customer_id = 13085
ORDER BY invoiced_at;
```

Index: `(customer_id, invoiced_at)`

| | Plan | Buffers | Time |
|---|---|---|---|
| Before | Parallel sequential scan, sort | 16,688 | 45 ms |
| After | Bitmap index scan, sort | 13 | 1 to 9 ms |

## 2. Top stock codes in one week

```sql
SELECT stock_code, sum(amount_gbp)
FROM mart.fact_sales
WHERE date BETWEEN '2011-11-01' AND '2011-11-07'
GROUP BY 1
ORDER BY 2 DESC
LIMIT 10;
```

Index: `(date) INCLUDE (stock_code, amount_gbp)`. The included columns allow an index-only scan, with no visits to the table.

| | Plan | Buffers | Time |
|---|---|---|---|
| Before | Parallel sequential scan, hash aggregate | 16,576 | 54 ms |
| After | Index-only scan, hash aggregate | 77 | 7 to 8 ms |

The "after" plan was taken following `VACUUM`, which an index-only scan needs to skip the table. A fresh build runs only `ANALYZE` and relies on autovacuum for that.

## Trade-off

The indexes take disk space and slow down writes. The mart is rebuilt as a whole and they are created after the data is inserted, so the cost is paid once per build.
