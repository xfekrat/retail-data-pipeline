# Query performance

Measured with `EXPLAIN (ANALYZE, BUFFERS)` on PostgreSQL 16 in Docker, on `mart.fact_sales` (1,038,817 rows). Single local runs, so treat times as indicative; buffer counts are the more stable comparison.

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
| Before | Parallel sequential scan, sort | 16,658 | 62.0 ms |
| After | Bitmap index scan, sort | 12 | 1.0 ms |

## 2. Top products in one week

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
| Before | Parallel sequential scan, hash aggregate | 16,576 | 59.5 ms |
| After | Index-only scan, hash aggregate | 77 | 8.0 ms |

The "after" plan was taken following `VACUUM`, which an index-only scan needs to skip the table.

## Trade-off

The indexes take disk space and slow down writes. The mart is rebuilt as a whole and they are created after the data is inserted, so the cost is paid once per build.
