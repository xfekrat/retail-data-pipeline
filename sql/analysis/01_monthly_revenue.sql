-- Net product revenue per month, change on the previous month and running total per year.
-- The data ends on 9 December 2011, so partial months are flagged, not compared.
WITH monthly AS (
    SELECT date_trunc('month', date)::date AS month,
           sum(amount_gbp)                 AS net_gbp,
           max(date)                       AS last_day
    FROM mart.fact_sales
    JOIN mart.dim_product USING (stock_code)
    WHERE line_type = 'product'
    GROUP BY 1
)
SELECT to_char(month, 'YYYY-MM') AS month,
       round(net_gbp)            AS net_gbp,
       CASE WHEN month = '2011-12-01' THEN NULL
            ELSE round(100 * (net_gbp / lag(net_gbp) OVER (ORDER BY month) - 1), 1)
       END                       AS change_pct,
       round(sum(net_gbp) OVER (PARTITION BY extract(year FROM month)
                                ORDER BY month)) AS year_to_date_gbp,
       month = '2011-12-01'      AS partial
FROM monthly
ORDER BY monthly.month;
