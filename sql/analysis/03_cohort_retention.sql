-- Share of each month's new customers who buy again 1, 3, 6 and 12 months later.
-- The data starts in December 2009, so that cohort also holds older customers.
WITH activity AS (
    SELECT DISTINCT customer_id, date_trunc('month', date)::date AS month
    FROM mart.fact_sales
    JOIN mart.dim_product USING (stock_code)
    WHERE customer_id <> 0 AND NOT is_cancellation AND line_type = 'product'
), cohorts AS (
    SELECT customer_id,
           month,
           min(month) OVER (PARTITION BY customer_id) AS cohort
    FROM activity
), offsets AS (
    SELECT customer_id,
           cohort,
           ((extract(year FROM month) - extract(year FROM cohort)) * 12
             + extract(month FROM month) - extract(month FROM cohort))::integer AS n
    FROM cohorts
)
SELECT to_char(cohort, 'YYYY-MM')                                     AS cohort,
       count(*) FILTER (WHERE n = 0)                                  AS customers,
       round(100.0 * count(*) FILTER (WHERE n = 1)  / count(*) FILTER (WHERE n = 0), 1) AS month_1_pct,
       round(100.0 * count(*) FILTER (WHERE n = 3)  / count(*) FILTER (WHERE n = 0), 1) AS month_3_pct,
       round(100.0 * count(*) FILTER (WHERE n = 6)  / count(*) FILTER (WHERE n = 0), 1) AS month_6_pct,
       round(100.0 * count(*) FILTER (WHERE n = 12) / count(*) FILTER (WHERE n = 0), 1) AS month_12_pct
FROM offsets
-- Only cohorts with at least 12 full months of follow-up.
WHERE cohort <= '2010-11-01'
GROUP BY offsets.cohort
ORDER BY offsets.cohort;
